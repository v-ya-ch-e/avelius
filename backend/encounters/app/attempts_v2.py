"""Path attempts and one-use server media admission. All upstream operations follow redemption."""
import hashlib
import hmac
import os
from dataclasses import dataclass
from datetime import UTC, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from avelius_contracts import v2
from avelius_contracts.access import SafeError
from avelius_contracts.models import Evidence
from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import and_, func, or_, select

from . import cases_client, realtime
from .course_progress import expired_step_ids
from .db import lock_key, transaction, utcnow
from .drain import DRAIN_FILE
from .models_v2 import PathAttempt, PathReview, PathWorkerState, TranscriptSnapshot
from .product_access import ProductAccess, learner, user_auth

router = APIRouter()
PASS_PERCENT = 50
StartKey = Annotated[UUID, Header(alias="Idempotency-Key")]


def seconds(setting, default):
    return timedelta(seconds=max(1, int(os.getenv(setting, default))))


def require_admissions(pinned_version=None):
    mode = os.getenv("AVELIUS_VOICE_MODE")
    if (os.getenv("AVELIUS_V2_ADMISSIONS") != "1" or mode not in {"fixture", "openai"}
            or not realtime.available() or DRAIN_FILE.exists()):
        raise SafeError(503, "admissions_paused", "New calls are temporarily unavailable.")
    config_version = os.getenv("AVELIUS_PROVIDER_CONFIG_VERSION")
    if mode == "openai" and (os.getenv("AVELIUS_OPENAI_PROJECT_VERIFIED") != "1"
                            or config_version != realtime.LIVE_CONFIG_VERSION
                            or (pinned_version is not None and pinned_version != config_version)
                            or not all(os.getenv(name) for name in ("AVELIUS_VOICE_DAILY_CALLS", "MAX_GLOBAL_CALLS",
                                                                    "MAX_SIMULTANEOUS_CALLS", "MAX_JOINS_PER_MINUTE"))):
        raise SafeError(503, "voice_unavailable", "Call connection is unavailable.")


def not_found():
    return SafeError(404, "not_found", "Resource not found.")


def get_attempt(session, attempt_id, access, *, owner_only=False, lock=False, pending_end=False):
    attempt = session.get(PathAttempt, attempt_id)
    if attempt is None:
        access.authorize()
        raise not_found()
    claims = access.authorize(path_id=attempt.path_id, allow_pending_end=pending_end)
    if attempt.mode == "preview":
        allowed = claims.role == "educator" and attempt.owner_sub == claims.sub
    else:
        allowed = (claims.role == "learner" and attempt.owner_sub == claims.sub
                   or claims.role == "educator" and not owner_only)
    if not allowed:
        raise not_found()
    if lock:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True, populate_existing=True)
        if attempt is None:
            raise not_found()
    return attempt, claims


def incomplete_exam(attempt):
    return (attempt.phase == "ended" and attempt.pin["brief"]["mode"] == "exam"
            and attempt.outcome != "ended_by_student")


def project(attempt):
    end = attempt.ended_at or utcnow()
    duration = (end - attempt.started_at).total_seconds() if attempt.started_at else 0
    fields = {name: getattr(attempt, name) for name in (
        "id", "path_id", "step_id", "publication_id", "draft_revision", "parent_attempt_id", "mode",
        "created_at", "started_at", "ended_at", "phase", "outcome", "closure", "transcript_status",
        "transcript_revision", "review_status", "review_reason",
    )}
    if attempt.auto_completed:
        fields["outcome"] = "objectives_completed"
    if incomplete_exam(attempt):
        fields.update(review_status="unavailable", review_reason="exam_incomplete")
    brief = attempt.pin["brief"]
    name = (v2.UNKNOWN_PATIENT if brief["mode"] == "exam" and
            (attempt.phase != "ended" or incomplete_exam(attempt)) else brief["patient_name"])
    return v2.Attempt(**fields, patient_name=name,
                      duration_ms=max(0, int(duration * 1000)))


def keyed_attempt(session, subject, key):
    lock_key(session, "v2-start", f"{subject}:{key}")
    return session.scalar(select(PathAttempt).where(PathAttempt.owner_sub == subject, PathAttempt.start_key == key))


def _reviewed_original_passes():
    return and_(PathAttempt.mode.in_(("practice", "exam")),
                PathAttempt.phase == "ended", PathAttempt.outcome == "ended_by_student",
                PathAttempt.review_status == "available",
                PathReview.content["score_percent"].as_integer() >= PASS_PERCENT)


def passed_steps(session, subject, path_id, publication_id):
    query = (select(PathAttempt.step_id).join(PathReview, (PathReview.attempt_id == PathAttempt.id)
             & (PathReview.revision == PathAttempt.transcript_revision))
             .where(PathAttempt.owner_sub == subject, PathAttempt.path_id == path_id,
                    PathAttempt.publication_id == publication_id, _reviewed_original_passes())
             .distinct())
    return set(session.scalars(query.union(expired_step_ids(subject, path_id, publication_id))))


def step_eligibility(steps, passed):
    can_start = True
    for step in steps:
        completed = step.step_id in passed
        yield step.step_id, completed, can_start
        can_start = can_start and completed


@router.post("/v2/attempts", status_code=201)
def start(body: v2.Start, start_key: StartKey, access: ProductAccess = Depends(learner)) -> v2.Attempt:
    path_id, step_id, publication_id = body.path_id, body.step_id, body.expected_publication_id
    claims = access.authorize(path_id=path_id)
    with transaction() as session:
        existing = keyed_attempt(session, claims.sub, start_key)
        if existing is not None:
            if (existing.mode not in {"practice", "exam"}
                    or (existing.path_id, existing.step_id, existing.publication_id) != (path_id, step_id, publication_id)):
                raise SafeError(409, "key_reused", "Use a new key for a new attempt.")
            return project(existing)
        require_admissions()
        pin = cases_client.resolve_step(path_id, step_id, v2.Resolve(expected_publication_id=publication_id))
        require_admissions(pin.provider_config_version)
        path = cases_client.published_path(path_id, publication_id)
        passed = passed_steps(session, claims.sub, path_id, publication_id)
        can_start = next((allowed for candidate, _, allowed in step_eligibility(path.steps, passed)
                          if candidate == step_id), None)
        if can_start is None:
            raise not_found()
        if not can_start:
            raise SafeError(409, "step_locked",
                            f"Score at least {PASS_PERCENT}% on each preceding case to unlock this one.")
        attempt = PathAttempt(owner_sub=claims.sub, start_key=start_key, path_id=path_id, step_id=step_id,
                              publication_id=publication_id, draft_revision=pin.draft_revision,
                              mode=pin.brief.mode, pin=pin.model_dump(mode="json"))
        session.add(attempt)
        session.flush()
        return project(attempt)


def _evaluated_review(session, attempt):
    if attempt.phase != "ended" or attempt.review_status != "available" or incomplete_exam(attempt):
        return None, None, False
    result = session.execute(select(PathReview.content, _reviewed_original_passes(), PathReview.recap_verified)
        .join(PathAttempt, PathAttempt.id == PathReview.attempt_id)
        .where(PathReview.attempt_id == attempt.id, PathReview.revision == attempt.transcript_revision)).one_or_none()
    if result is None:
        return None, None, False
    review = v2.Review.model_validate(result[0])
    passed = bool(result[1]) if attempt.mode in {"practice", "exam"} and review.score_percent is not None else None
    return review, passed, result[2]


def current_review(session, attempt):
    return _evaluated_review(session, attempt)[0]


def assessment_detail(session, attempt):
    from .assessment import assessable_turns
    from .recap import conversation_recap, practice_focus

    review, passed, recap_verified = _evaluated_review(session, attempt)
    recap = None
    ongoing_review = (attempt.phase == "ended" and attempt.review_status in {"preparing", "failed"}
                      and attempt.transcript_revision > 0 and not incomplete_exam(attempt))
    if review is not None or ongoing_review:
        snapshot = session.get(TranscriptSnapshot, (attempt.id, attempt.transcript_revision))
        saved = snapshot.turns if snapshot else []
        turns = {turn["id"]: turn for turn in assessable_turns(saved)}
        complete = attempt.transcript_status == "complete" and len(turns) == len(saved)
        if review is None and turns:
            summary, _ = conversation_recap(turns, set(), complete=complete)
            recap = v2.ReviewRecap(transcript_revision=attempt.transcript_revision, summary=summary)
    if review is not None:
        # Only recap text with worker provenance and present evidence may survive a read.
        valid_sources = []
        if recap_verified:
            for source in review.summary_evidence:
                turn = turns.get(str(source.turn_id))
                if turn and source.quote.strip() and source.quote in turn["text"]:
                    valid_sources.append(turn["speaker"])
        if (len(valid_sources) != len(review.summary_evidence)
                or set(valid_sources) != {"student", "patient"}):
            cited = {str(source.turn_id) for outcome in review.objectives for source in outcome.evidence}
            review.summary, evidence = conversation_recap(turns, cited, complete=complete)
            review.summary_evidence = [Evidence.model_validate(source) for source in evidence]
        if review.next_step is None:
            review.next_step = practice_focus(review.summary_evidence, attempt.pin["assessment"]["objectives"],
                                              [outcome.model_dump() for outcome in review.objectives],
                                              attempt.pin["brief"]["mode"])
    return v2.Detail(attempt=project(attempt), review=review, passed=passed, recap=recap)


@router.get("/v2/attempts/{attempt_id}")
def detail(attempt_id: UUID, access: ProductAccess = Depends(user_auth)) -> v2.Detail:
    with transaction() as session:
        attempt, _ = get_attempt(session, attempt_id, access, lock=True)
        return assessment_detail(session, attempt)


def _finish(session, attempt, reason, now):
    if attempt.phase == "ended":
        return
    attempt.phase = "ended"
    attempt.ended_at = max(now, attempt.started_at or attempt.created_at)
    attempt.outcome = reason if attempt.started_at else "failed_to_start"
    attempt.ticket_nonce = attempt.ticket_expires_at = None
    attempt.detached = False
    if attempt.provider_id and attempt.closure == "open":
        attempt.closure = "closing"
    elif attempt.binding_intent_at and attempt.closure == "not_opened":
        attempt.closure = "unconfirmed"
    from .stream_evidence import status
    snapshot = session.get(TranscriptSnapshot, (attempt.id, attempt.transcript_revision))
    attempt.transcript_status = status(snapshot.turns if snapshot else [], ended=True, interrupted=reason == "interrupted")
    settle_review(session, attempt)


def settle_review(session, attempt):
    from .assessment_jobs import changed

    changed(session, attempt)


@router.post("/v2/attempts/{attempt_id}/end")
def end(attempt_id: UUID, body: v2.End, access: ProductAccess = Depends(user_auth)) -> v2.Attempt:
    with transaction() as session:
        attempt, _ = get_attempt(session, attempt_id, access, owner_only=True, lock=True, pending_end=True)
        _finish(session, attempt, body.reason, utcnow())
        return project(attempt)


def _expired(attempt, now):
    if attempt.phase == "joining":
        return now >= attempt.created_at + seconds("JOIN_DEADLINE_SECONDS", 30)
    return now >= attempt.last_activity_at + seconds("IDLE_TIMEOUT_SECONDS", 60)


def _ticket(attempt, live_progress=False):
    secret = os.getenv("JOIN_ENCRYPTION_KEY", "")
    if len(secret) < 32:
        raise SafeError(503, "voice_unavailable", "Call connection is unavailable.")
    scope = "avelius.media.v2:live-progress" if live_progress else "avelius.media.v2"
    message = f"{scope}:{attempt.id}:{attempt.ticket_nonce}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def _issue(attempt_id, access, can_resume, resume_pending, live_progress):
    with transaction() as session:
        attempt, _ = get_attempt(session, attempt_id, access, owner_only=True, lock=True)
        require_admissions(attempt.pin["provider_config_version"])
        now = utcnow()
        if attempt.phase == "ended" or _expired(attempt, now):
            _finish(session, attempt, "interrupted", now)
        else:
            if attempt.binding_intent_at and not (attempt.detached and can_resume(attempt.id)):
                if resume_pending(attempt.id):
                    raise SafeError(409, "resume_pending", "The call is still reconnecting. Try again shortly.")
                raise SafeError(409, "resume_unavailable", "Finish this attempt to review the call.")
            if attempt.ticket_nonce is None or attempt.ticket_expires_at <= now:
                if attempt.binding_intent_at is None:
                    _check_capacity(session, attempt.owner_sub, now, consume=False)
                attempt.ticket_nonce = uuid4()
                attempt.ticket_expires_at = now + timedelta(seconds=15)
            return v2.Join(transport="avelius.media.v2", media_path=f"/v2/attempts/{attempt.id}/media",
                           ticket=_ticket(attempt, live_progress and attempt.mode == "practice"),
                           expires_at=attempt.ticket_expires_at.astimezone(UTC))
    raise SafeError(409, "call_ended", "The call has ended.")


@router.post("/v2/attempts/{attempt_id}/join")
def join(attempt_id: UUID, request: Request, access: ProductAccess = Depends(user_auth),
         live_progress: bool = False) -> v2.Join:
    return _issue(attempt_id, access, getattr(request.app.state, "can_resume", lambda _: False),
                  getattr(request.app.state, "resume_pending", lambda _: False), live_progress)


def _check_capacity(session, owner, now, *, consume):
    lock_key(session, "v2-capacity", "global")
    # A lost relay cannot prove closure, but the upstream cannot outlive its session limit.
    possible_remote_session = now - timedelta(hours=1)
    live = select(func.count()).select_from(PathAttempt).where(
        PathAttempt.binding_intent_at.is_not(None),
        or_(PathAttempt.phase != "ended", (PathAttempt.closure.in_(("closing", "unconfirmed")) &
                                           (PathAttempt.binding_intent_at >= possible_remote_session))),
    )
    # A deliberately finished call cannot reattach. It still counts toward the global
    # remote-session bound until closure is confirmed or the provider deadline passes.
    learner_live = live.where(PathAttempt.owner_sub == owner,
                              or_(PathAttempt.phase != "ended", PathAttempt.provider_id.is_(None),
                                  PathAttempt.outcome.is_distinct_from("ended_by_student")))
    recent = select(func.count()).select_from(PathAttempt).where(
        PathAttempt.owner_sub == owner, PathAttempt.binding_intent_at > now - timedelta(minutes=1))
    counter_key = "voice-issuance:" + now.date().isoformat()
    setting = os.getenv("AVELIUS_VOICE_DAILY_CALLS", "10000")
    subject_setting = os.getenv("AVELIUS_VOICE_DAILY_CALLS_PER_SUBJECT")
    try:
        limits = {counter_key: None if setting == "unlimited" else int(setting)}
        if subject_setting is not None:
            subject_key = f"{counter_key}:{hashlib.sha256(owner.encode()).hexdigest()}"
            limits[subject_key] = int(subject_setting)
    except ValueError:
        raise SafeError(503, "voice_unavailable", "Call connection is unavailable.") from None
    counters = {key: session.get(PathWorkerState, key) for key in limits}
    exhausted = any(limit is not None and (counters[key].count if counters[key] else 0) >= limit
                    for key, limit in limits.items())
    if (exhausted
            or session.scalar(recent) >= int(os.getenv("MAX_JOINS_PER_MINUTE", 6))
            or session.scalar(learner_live) >= int(os.getenv("MAX_SIMULTANEOUS_CALLS", 2))
            or session.scalar(live) >= int(os.getenv("MAX_GLOBAL_CALLS", 12))):
        raise SafeError(429, "join_limit", "Try joining again later.", retry_after=60)
    if not consume:
        return
    for key, counter in counters.items():
        if counter is None:
            session.add(PathWorkerState(key=key, updated_at=now, count=1))
        else:
            counter.count += 1
            counter.updated_at = now


@dataclass(frozen=True)
class RelayBinding:
    attempt_id: UUID
    epoch: int
    actor_card: dict
    playback_history: list
    reconnect: bool
    case_id: UUID
    mode: str
    provider_config_version: str = "realtime-en-v1"
    attempt_mode: str = "practice"
    live_progress: bool = False


def redeem(attempt_id, ticket, can_resume=None):
    """Commit an irreversible binding intent before the caller opens the provider socket."""
    require_admissions()
    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        now = utcnow()
        if (attempt is None or attempt.phase == "ended" or _expired(attempt, now)
                or attempt.ticket_nonce is None or attempt.ticket_expires_at <= now
                or not isinstance(ticket, str) or not ticket.isascii()):
            raise SafeError(401, "invalid_admission", "Media admission is unavailable.")
        live_progress = attempt.mode == "practice" and hmac.compare_digest(_ticket(attempt, True), ticket)
        if not live_progress and not hmac.compare_digest(_ticket(attempt), ticket):
            raise SafeError(401, "invalid_admission", "Media admission is unavailable.")
        require_admissions(attempt.pin["provider_config_version"])
        reconnect = attempt.binding_intent_at is not None
        if reconnect and not (attempt.detached and attempt.provider_id and can_resume and can_resume(attempt.id)):
            raise SafeError(409, "session_bound", "Finish this attempt to review the call.")
        if not reconnect:
            _check_capacity(session, attempt.owner_sub, now, consume=True)
            attempt.binding_intent_at = now
        attempt.media_epoch += 1
        attempt.detached = False
        attempt.live_progress = live_progress
        attempt.ticket_nonce = attempt.ticket_expires_at = None
        pin = v2.Bundle.model_validate(attempt.pin)
        return RelayBinding(attempt.id, attempt.media_epoch, pin.actor.model_dump(mode="json"), attempt.replay_history,
                            reconnect, pin.case_id, pin.brief.mode, pin.provider_config_version, attempt.mode,
                            attempt.live_progress)


def mark_open(attempt_id, epoch, provider_id):
    if not isinstance(provider_id, str) or not 1 <= len(provider_id) <= 256:
        raise SafeError(503, "invalid_session", "Call connection is unavailable.")
    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        if attempt is None or attempt.phase == "ended" or attempt.media_epoch != epoch or not attempt.binding_intent_at:
            raise SafeError(409, "call_ended", "The call has ended.")
        if attempt.provider_id and attempt.provider_id != provider_id:
            raise SafeError(409, "session_bound", "Finish this attempt to review the call.")
        now = utcnow()
        attempt.provider_id = provider_id
        attempt.phase, attempt.closure = "active", "open"
        attempt.started_at = attempt.started_at or max(attempt.created_at, now)
        attempt.last_activity_at = now


def is_open(attempt_id, provider_id):
    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        # The ticket can advance the media epoch before the device socket attaches.
        if not attempt or attempt.provider_id != provider_id or attempt.phase == "ended":
            return False
        now = utcnow()
        if _expired(attempt, now):
            _finish(session, attempt, "interrupted", now)
            return False
        if now - attempt.last_activity_at > timedelta(seconds=4):
            attempt.last_activity_at = now
        return True


def _active_practice(attempt, epoch):
    return (attempt is not None and attempt.phase == "active" and attempt.media_epoch == epoch
            and not attempt.detached and attempt.live_progress and attempt.mode == "practice")


def objectives_ready(attempt_id, epoch):
    from .live_progress import all_demonstrated

    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        return _active_practice(attempt, epoch) and all_demonstrated(session, attempt)


def finish_objectives(attempt_id, epoch, farewell_id, farewell_text):
    """Recheck the evidence and commit the same terminal transition as a manual End."""
    from .live_progress import all_demonstrated

    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        if not _active_practice(attempt, epoch) or not all_demonstrated(session, attempt):
            return False
        snapshot = session.get(TranscriptSnapshot, (attempt.id, attempt.transcript_revision))
        played = next((turn for turn in reversed(snapshot.turns) if turn["speaker"] == "patient"), None)
        if (not played or played["id"] != str(farewell_id) or played["text"] != farewell_text
                or played["delivery"] != "played" or played["finality"] != "final"):
            return False
        # Keep the established successful terminal category readable on rollback.
        attempt.auto_completed = True
        _finish(session, attempt, "ended_by_student", utcnow())
        return True


def mark_detached(attempt_id, epoch):
    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        if attempt and attempt.media_epoch == epoch and attempt.phase == "active":
            attempt.detached = True


def mark_interrupted(attempt_id, provider_id):
    """Commit the outcome independently of provider teardown."""
    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        if attempt and attempt.provider_id == provider_id and attempt.binding_intent_at:
            _finish(session, attempt, "interrupted", utcnow())
            return "objectives_completed" if attempt.auto_completed else attempt.outcome


def mark_closed(attempt_id, epoch, confirmed, *, provider_id=None):
    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        if not attempt or not attempt.binding_intent_at:
            return
        owns_binding = attempt.provider_id == provider_id if provider_id is not None else attempt.media_epoch == epoch
        if owns_binding:
            _finish(session, attempt, "interrupted", utcnow())
            if attempt.closure != "confirmed":
                waiting_for_media = attempt.closure == "closing" and attempt.review_status == "preparing"
                attempt.closure = "confirmed" if confirmed else "unconfirmed"
                if waiting_for_media:
                    settle_review(session, attempt)


def mark_lost(attempt_id, epoch):
    mark_closed(attempt_id, epoch, confirmed=False)


def expire_calls(now=None):
    now = now or utcnow()
    join_cutoff = now - seconds("JOIN_DEADLINE_SECONDS", 30)
    idle_cutoff = now - seconds("IDLE_TIMEOUT_SECONDS", 60)
    with transaction() as session:
        query = select(PathAttempt).where(
            ((PathAttempt.phase == "joining") & (PathAttempt.created_at <= join_cutoff)) |
            ((PathAttempt.phase == "active") & (PathAttempt.last_activity_at <= idle_cutoff)) |
            ((PathAttempt.closure == "closing") & (PathAttempt.ended_at <= idle_cutoff))
        ).order_by(PathAttempt.id).limit(100).with_for_update(skip_locked=True)
        for attempt in session.scalars(query):
            _finish(session, attempt, "interrupted", now)
            if attempt.closure == "closing":
                attempt.closure = "unconfirmed"
