"""Coalesced path observations and revision-fenced, higher-priority final assessments."""
import os
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert

from avelius_contracts.access import SafeError
from avelius_contracts import v2
from .assessment import AssessmentError, Sample, assess
from .attempts_v2 import assessment_detail, current_review, get_attempt, incomplete_exam, not_found
from .db import transaction, utcnow
from .models_v2 import PathAttempt, PathJob, PathObservation, PathReview, PathWorkerState, TranscriptSnapshot
from .product_access import ProductAccess, user_auth

router = APIRouter()
MAX_TRIES = 4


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
    stale = PathJob.revision != attempt.transcript_revision
    if ended:
        stale = or_(stale, PathJob.kind == "observe")
    session.execute(delete(PathJob).where(PathJob.attempt_id == attempt.id, stale))
    session.execute(delete(PathObservation).where(PathObservation.attempt_id == attempt.id,
                                                  PathObservation.revision != attempt.transcript_revision))
    if incomplete_exam(attempt):
        session.execute(delete(PathJob).where(PathJob.attempt_id == attempt.id))
        attempt.review_status, attempt.review_reason = "unavailable", "exam_incomplete"
        return
    completed_exam = ended and attempt.pin["brief"]["mode"] == "exam"
    if not attempt.transcript_revision and not completed_exam:
        if ended:
            attempt.review_status, attempt.review_reason = "unavailable", "no_usable_transcript"
        return
    if ended:
        if current_review(session, attempt) is not None:
            return
        attempt.review_status, attempt.review_reason = "preparing", None
    # The API queues work even when a worker is unavailable. Only workers reserve provider usage.
    now = utcnow()
    statement = insert(PathJob).values(attempt_id=attempt.id, kind="review" if ended else "observe",
                        revision=attempt.transcript_revision, tries=0,
                        run_after=now if ended else now + timedelta(seconds=2))
    session.execute(statement.on_conflict_do_nothing())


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


def claim(now):
    with transaction() as session:
        query = select(PathJob).where(PathJob.run_after <= now,
            or_(PathJob.lease_id.is_(None), PathJob.lease_until <= now)).order_by(
            case((PathJob.kind == "review", 0), else_=1), PathJob.run_after, PathJob.attempt_id
            ).limit(1).with_for_update(skip_locked=True)
        job = session.scalar(query)
        if job:
            job.lease_id, job.lease_until = uuid4(), now + LEASE_TIME
            job.tries += 1
            return Lease(job.attempt_id, job.kind, job.revision, job.lease_id, job.tries)


def _locked(session, lease, clock):
    attempt = session.get(PathAttempt, lease.attempt_id, with_for_update=True)
    job = session.get(PathJob, (lease.attempt_id, lease.kind, lease.revision), with_for_update=True)
    if not attempt or not job or job.lease_id != lease.id or job.lease_until <= clock():
        return None, None
    if incomplete_exam(attempt):
        session.delete(job)
        attempt.review_status, attempt.review_reason = "unavailable", "exam_incomplete"
        return None, None
    if attempt.transcript_revision != lease.revision or (lease.kind == "review") != (attempt.phase == "ended"):
        session.delete(job)
        return None, None
    return attempt, job


def _reserve(session, attempt, job, now):
    if job.kind == "observe":
        if attempt.observation_calls >= _cap("AVELIUS_OBSERVATIONS_PER_CALL", 2, 16):
            return False
        attempt.observation_calls += 1
    if os.getenv("AVELIUS_REVIEW_MODE") != "openai":
        return True
    unlimited = os.getenv("AVELIUS_REVIEW_DAILY_REQUESTS") == "unlimited"
    limit = None if unlimited else _cap("AVELIUS_REVIEW_DAILY_REQUESTS", 0, 100000)
    key = f"responses:{now.date()}"
    _reserve_responses(session, key, limit, now)
    if "AVELIUS_REVIEW_DAILY_REQUESTS_PER_SUBJECT" in os.environ:
        subject_key = f"{key}:{sha256(attempt.owner_sub.encode()).hexdigest()}"
        _reserve_responses(session, subject_key, _cap("AVELIUS_REVIEW_DAILY_REQUESTS_PER_SUBJECT", 0, 100000), now)
    return True


def _reserve_responses(session, key, limit, now):
    allowance = insert(PathWorkerState).values(key=key, count=2, updated_at=now)
    if (limit is not None and limit < 2) or session.scalar(allowance.on_conflict_do_update(
            index_elements=["key"], set_={"count": PathWorkerState.count + 2, "updated_at": now},
            where=None if limit is None else PathWorkerState.count + 2 <= limit).returning(PathWorkerState.count)) is None:
        raise AssessmentError("review_budget")


def prepare(lease, clock):
    with transaction() as session:
        attempt, job = _locked(session, lease, clock)
        if job is None:
            return None
        if job.tries > MAX_TRIES:
            raise AssessmentError("review_attempts_exhausted")
        snapshot = session.get(TranscriptSnapshot, (attempt.id, job.revision))
        if snapshot is None and job.revision != 0:
            raise AssessmentError("transcript_unavailable")
        turns = snapshot.turns if snapshot else []
        from .stream_evidence import disclosures

        pin = attempt.pin
        sample = Sample(attempt.id, job.revision, pin["assessment"]["objectives"], turns,
                        pin["brief"]["mode"], attempt.transcript_status == "complete",
                        tuple(pin["assessment"]["case_context"]), pin["reviewer_policy_version"],
                        tuple(disclosures(pin, turns)))
        # No-evidence results are derived locally and consume no provider allowance.
        if sample.assessable_turns() and not _reserve(session, attempt, job, clock()):
            session.delete(job)
            return None
        return sample


def finish(lease, clock, *, content=None, error=None):
    with transaction() as session:
        attempt, job = _locked(session, lease, clock)
        if job is None:
            return False
        if error and job.tries < MAX_TRIES and error in {"review_timeout", "review_rate_limit",
                                                         "invalid_review", "analysis_failed"}:
            job.lease_id = job.lease_until = None
            job.run_after = clock() + timedelta(seconds=2 ** job.tries)
            return True
        if error:
            if job.kind == "review":
                attempt.review_status, attempt.review_reason = "failed", error
        else:
            table = PathReview if job.kind == "review" else PathObservation
            session.execute(insert(table).values(attempt_id=attempt.id, revision=job.revision,
                                                content=content).on_conflict_do_nothing())
            if job.kind == "review":
                attempt.review_status, attempt.review_reason = "available", None
        session.delete(job)
        return True


def run_once(clock=utcnow, reviewer=assess):
    lease = claim(clock())
    if lease is None:
        return False
    try:
        sample = prepare(lease, clock)
        if sample is not None:
            content = reviewer(sample)
            finish(lease, clock, content=content)
    except AssessmentError as exc:
        finish(lease, clock, error=str(exc))
    except Exception:
        # Provider payloads and errors may contain private dialogue.
        finish(lease, clock, error="analysis_failed")
    return True
