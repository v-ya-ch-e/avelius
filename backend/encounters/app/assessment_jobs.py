"""Coalesced path observations and revision-fenced, higher-priority final assessments."""
import os
from dataclasses import dataclass, replace
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert

from avelius_contracts.access import SafeError
from avelius_contracts import v2
from . import live_progress
from .assessment import AssessmentError, AssessmentResult, Sample, assessable_turns, evaluate, observe
from .attempts_v2 import assessment_detail, current_review, get_attempt, incomplete_exam, not_found
from .db import transaction, utcnow
from .models_v2 import PathAttempt, PathJob, PathObservation, PathReview, PathWorkerState, TranscriptSnapshot
from .product_access import ProductAccess, user_auth

router = APIRouter()
REVIEW_TRIES = 2
REVIEW_RETRY_ERRORS = {"review_provider_unavailable", "review_rate_limit"}
OBSERVATION_TRIES = 2
OBSERVATION_RETRY_ERRORS = REVIEW_RETRY_ERRORS | {"review_timeout", "invalid_review", "analysis_failed"}
OBSERVATION_DELAY = timedelta(seconds=1)
MEDIA_SETTLE_GRACE = timedelta(seconds=16)


@dataclass(frozen=True)
class Lease:
    attempt_id: UUID
    kind: str
    revision: int
    id: UUID
    tries: int


LEASE_TIME = timedelta(seconds=60)


def _cap(name, default, maximum):
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        raise AssessmentError("review_configuration") from None
    if not 0 <= value <= maximum:
        raise AssessmentError("review_configuration")
    return value


def changed(session, attempt):
    """Called under the parent lock, in the transaction that changes evidence or ends a call."""
    ended = attempt.phase == "ended"
    stale = (PathJob.kind == "review") & (PathJob.revision != attempt.transcript_revision)
    if ended:
        stale = or_(stale, PathJob.kind == "observe")
    session.execute(delete(PathJob).where(PathJob.attempt_id == attempt.id, stale))
    if not ended:
        if live_progress.enabled(attempt) and attempt.transcript_revision:
            current = live_progress.snapshot_turns(session, attempt)
            previous = live_progress.snapshot_turns(session, attempt, attempt.transcript_revision - 1)
            if _new_evidence(previous, current):
                _queue_observation(session, attempt, utcnow())
        return

    session.execute(delete(PathObservation).where(PathObservation.attempt_id == attempt.id))
    if incomplete_exam(attempt):
        session.execute(delete(PathJob).where(PathJob.attempt_id == attempt.id))
        attempt.review_status, attempt.review_reason = "unavailable", "exam_incomplete"
        return
    waiting_for_media = attempt.closure == "closing"
    if not _has_review_input(attempt) and not waiting_for_media:
        session.execute(delete(PathJob).where(PathJob.attempt_id == attempt.id, PathJob.kind == "review"))
        attempt.review_status, attempt.review_reason = "unavailable", "no_usable_transcript"
        return
    if current_review(session, attempt) is not None:
        return
    attempt.review_status, attempt.review_reason = "preparing", None
    # The API queues work even when a worker is unavailable. Only workers reserve provider usage.
    now = utcnow()
    run_after = max(now, attempt.ended_at + MEDIA_SETTLE_GRACE) if waiting_for_media else now
    statement = insert(PathJob).values(attempt_id=attempt.id, kind="review",
                        revision=attempt.transcript_revision, tries=0,
                        run_after=run_after)
    session.execute(statement.on_conflict_do_update(
        index_elements=["attempt_id", "kind", "revision"], set_={"run_after": statement.excluded.run_after},
        where=(PathJob.tries == 0) & (PathJob.run_after > statement.excluded.run_after)))


def _has_review_input(attempt):
    return attempt.transcript_revision > 0 or attempt.pin["brief"]["mode"] == "exam"


def _queue_observation(session, attempt, now):
    # A fixed delay coalesces nearby turns without moving the deadline as speech continues.
    if session.scalar(select(PathJob.revision).where(PathJob.attempt_id == attempt.id,
                                                       PathJob.kind == "observe").limit(1)) is None:
        statement = insert(PathJob).values(attempt_id=attempt.id, kind="observe",
                    revision=attempt.transcript_revision, tries=0, run_after=now + OBSERVATION_DELAY)
        session.execute(statement.on_conflict_do_nothing())


def _new_evidence(previous, current):
    # Removing eligibility immediately retracts any affected mark. Wait for
    # the new words to settle before spending a check on a mutable turn.
    by_id = {turn["id"]: turn for turn in previous}
    return any(by_id.get(turn["id"]) != turn for turn in current)


@router.post("/v2/attempts/{attempt_id}/review/retry")
def retry_review(attempt_id: UUID, access: ProductAccess = Depends(user_auth)) -> v2.Detail:
    with transaction() as session:
        attempt, claims = get_attempt(session, attempt_id, access, lock=True)
        if (claims.role == "educator" and attempt.mode not in {"practice", "exam"}
                and not (attempt.mode == "preview" and attempt.owner_sub == claims.sub)):
            raise not_found()
        if attempt.phase != "ended":
            raise SafeError(409, "call_active", "Finish the call to review it.")
        if attempt.review_status == "failed":
            changed(session, attempt)
        return assessment_detail(session, attempt)


def claim(now, kind=None):
    with transaction() as session:
        query = select(PathJob).where(PathJob.run_after <= now,
            or_(PathJob.lease_id.is_(None), PathJob.lease_until <= now))
        if kind is not None:
            query = query.where(PathJob.kind == kind)
        query = query.order_by(
            case((PathJob.kind == "review", 0), else_=1), PathJob.run_after, PathJob.attempt_id
            ).limit(1).with_for_update(skip_locked=True)
        job = session.scalar(query)
        if job:
            job.lease_id, job.lease_until = uuid4(), now + LEASE_TIME
            job.tries += 1
            return Lease(job.attempt_id, job.kind, job.revision, job.lease_id, job.tries)


def _locked(session, lease, clock, *, require_unexpired=True):
    attempt = session.get(PathAttempt, lease.attempt_id, with_for_update=True)
    job = session.get(PathJob, (lease.attempt_id, lease.kind, lease.revision), with_for_update=True)
    if (not attempt or not job or job.lease_id != lease.id
            or (require_unexpired and job.lease_until <= clock())):
        return None, None
    if incomplete_exam(attempt):
        session.delete(job)
        attempt.review_status, attempt.review_reason = "unavailable", "exam_incomplete"
        return None, None
    valid = (attempt.phase == "ended" and attempt.transcript_revision == lease.revision
             if lease.kind == "review" else live_progress.enabled(attempt))
    if not valid:
        session.delete(job)
        return None, None
    return attempt, job


def _reserve(session, attempt, job, now):
    observing = job.kind == "observe"
    if observing and attempt.observation_calls >= _cap("AVELIUS_OBSERVATIONS_PER_CALL", 16, 32):
        return False
    if os.getenv("AVELIUS_REVIEW_MODE") == "openai":
        _reserve_allowance(session, attempt, now, observing=observing, requests=1 if observing else 2)
    if observing:
        attempt.observation_calls += 1
    return True


def _reserve_allowance(session, attempt, now, *, observing, requests):
    daily_setting = "AVELIUS_LIVE_REVIEW_DAILY_REQUESTS" if observing else "AVELIUS_REVIEW_DAILY_REQUESTS"
    subject_setting = f"{daily_setting}_PER_SUBJECT"
    unlimited = not observing and os.getenv(daily_setting) == "unlimited"
    limit = None if unlimited else _cap(daily_setting, 0, 100000)
    key = f"responses:{now.date()}" + (":observe" if observing else "")
    _reserve_responses(session, key, limit, now, requests)
    if subject_setting in os.environ:
        subject_key = f"{key}:{sha256(attempt.owner_sub.encode()).hexdigest()}"
        _reserve_responses(session, subject_key, _cap(subject_setting, 0, 100000), now, requests)


def _reserve_responses(session, key, limit, now, requests):
    allowance = insert(PathWorkerState).values(key=key, count=requests, updated_at=now)
    if (limit is not None and limit < requests) or session.scalar(allowance.on_conflict_do_update(
            index_elements=["key"], set_={"count": PathWorkerState.count + requests, "updated_at": now},
            where=None if limit is None else PathWorkerState.count + requests <= limit).returning(PathWorkerState.count)) is None:
        raise AssessmentError("review_budget")


def prepare(lease, clock):
    with transaction() as session:
        attempt, job = _locked(session, lease, clock)
        if job is None:
            return None
        observing = job.kind == "observe"
        if job.tries > (OBSERVATION_TRIES if observing else REVIEW_TRIES):
            raise AssessmentError("review_attempts_exhausted")
        if not observing and not _has_review_input(attempt):
            attempt.review_status, attempt.review_reason = "unavailable", "no_usable_transcript"
            session.delete(job)
            return None
        revision = attempt.transcript_revision if observing else job.revision
        snapshot = session.get(TranscriptSnapshot, (attempt.id, revision))
        if snapshot is None and revision != 0:
            raise AssessmentError("transcript_unavailable")
        turns = snapshot.turns if snapshot else []
        pin = attempt.pin
        objectives = pin["assessment"]["objectives"]
        eligible = assessable_turns(turns)
        if observing:
            objectives = live_progress.remaining_objectives(session, attempt, eligible)
            if not objectives or not any(turn["speaker"] == "student" for turn in eligible):
                session.delete(job)
                return None
        sample = Sample(attempt.id, revision, objectives, turns,
                        pin["brief"]["mode"], attempt.transcript_status == "complete",
                        tuple(pin["assessment"]["case_context"]), pin["reviewer_policy_version"],
                        tuple(pin["actor"]["facts"]),
                        recap_allowed=not observing and {t["speaker"] for t in eligible} == {"student", "patient"})
        # No-evidence results are derived locally and consume no provider allowance.
        now = clock()
        if eligible and not _reserve(session, attempt, job, now):
            session.delete(job)
            return None
        if sample.recap_allowed and os.getenv("AVELIUS_REVIEW_MODE") == "openai":
            try:
                with session.begin_nested():
                    _reserve_allowance(session, attempt, now, observing=False, requests=2)
            except AssessmentError as exc:
                if str(exc) != "review_budget":
                    raise
                sample = replace(sample, recap_allowed=False)
        return sample


def finish(lease, clock, *, content=None, error=None, observed_revision=None):
    with transaction() as session:
        observing = lease.kind == "observe"
        # A final result can commit until another claim replaces its lease ID.
        attempt, job = _locked(session, lease, clock, require_unexpired=observing)
        if job is None:
            return False
        retry_errors = OBSERVATION_RETRY_ERRORS if observing else REVIEW_RETRY_ERRORS
        if error in retry_errors and job.tries < (OBSERVATION_TRIES if observing else REVIEW_TRIES):
            job.lease_id = job.lease_until = None
            job.run_after = clock() + timedelta(seconds=2 ** job.tries if observing else 1)
            return True
        session.delete(job)
        if observing:
            if observed_revision is not None:
                source = live_progress.snapshot_turns(session, attempt, observed_revision)
                current = (source if observed_revision == attempt.transcript_revision
                           else live_progress.snapshot_turns(session, attempt))
                if not error:
                    live_progress.save_observation(session, attempt, source, current, content)
                if _new_evidence(source, current):
                    _queue_observation(session, attempt, clock())
        elif error:
            attempt.review_status, attempt.review_reason = "failed", error
        else:
            recap_verified = False
            if isinstance(content, AssessmentResult):
                from .stream_evidence import store_disclosures

                store_disclosures(session, attempt, content.disclosures)
                recap_verified = content.recap_verified
                content = content.review
            session.execute(insert(PathReview).values(attempt_id=attempt.id, revision=job.revision,
                content=content, recap_verified=recap_verified).on_conflict_do_nothing())
            attempt.review_status, attempt.review_reason = "available", None
        return True


def run_once(clock=utcnow, reviewer=evaluate, observer=observe, *, kind=None):
    lease = claim(clock(), kind)
    if lease is None:
        return False
    observed_revision = None
    try:
        sample = prepare(lease, clock)
        if sample is not None:
            if lease.kind == "observe":
                observed_revision = sample.revision
                content = observer(sample)
            else:
                content = reviewer(sample)
            finish(lease, clock, content=content, observed_revision=observed_revision)
    except AssessmentError as exc:
        finish(lease, clock, error=str(exc), observed_revision=observed_revision)
    except Exception:
        # Provider payloads and errors may contain private dialogue.
        finish(lease, clock, error="analysis_failed", observed_revision=observed_revision)
    return True
