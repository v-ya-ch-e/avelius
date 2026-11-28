"""Postgres-backed leases. All result writes occur after a fresh lease and revision check."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .db import transaction
from .interfaces import Apply, JobHandler
from .models import Attempt, Job

MAX_TRIES = 4
LEASE_TIME = timedelta(seconds=30)


def utcnow():
    return datetime.now(UTC)


def enqueue(session: Session, attempt_id: UUID, kind: str, revision: int, run_after: datetime):
    session.execute(insert(Job).values(attempt_id=attempt_id, kind=kind, revision=revision,
                                       run_after=run_after, tries=0).on_conflict_do_nothing())


@dataclass(frozen=True)
class Lease:
    attempt_id: UUID
    kind: str
    revision: int
    id: UUID
    tries: int


def claim(now: datetime, kinds=None) -> Lease | None:
    with transaction() as session:
        query = select(Job).where(Job.run_after <= now, or_(Job.lease_until.is_(None), Job.lease_until <= now))
        if kinds is not None:
            query = query.where(Job.kind.in_(kinds))
        job = session.scalar(query.order_by(Job.run_after, Job.attempt_id, Job.kind, Job.revision)
                             .limit(1).with_for_update(skip_locked=True))
        if job is None:
            return None
        job.lease_id = uuid4()
        job.lease_until = now + LEASE_TIME
        job.tries += 1
        return Lease(job.attempt_id, job.kind, job.revision, job.lease_id, job.tries)


def _locked(session, lease, clock):
    # Mutation order matches the transcript endpoint: parent first, then job.
    attempt = session.get(Attempt, lease.attempt_id, with_for_update=True)
    job = session.get(Job, (lease.attempt_id, lease.kind, lease.revision), with_for_update=True)
    now = clock() if callable(clock) else clock
    if job is None or job.lease_id != lease.id or job.lease_until <= now:
        return None, None
    if job.kind == "review" and attempt.transcript_revision != job.revision:
        session.delete(job)
        return None, None
    return attempt, job


def complete(lease: Lease, apply: Apply, now: datetime | Callable[[], datetime]) -> bool:
    with transaction() as session:
        attempt, job = _locked(session, lease, now)
        if job is None:
            return False
        apply(session)
        session.delete(job)
        return True


def fail(lease: Lease, now: datetime | Callable[[], datetime]) -> bool:
    with transaction() as session:
        attempt, job = _locked(session, lease, now)
        if job is None:
            return False
        now = now() if callable(now) else now
        if job.tries >= MAX_TRIES:
            if job.kind == "review":
                attempt.review_status = "failed"
                attempt.review_reason = "analysis_failed"
            elif job.kind == "close":
                attempt.closure = "unconfirmed"
            elif job.kind == "finalize":
                # Finalization can fail on a provider lookup. Settle the recorded evidence locally.
                from .transcript import settle_local
                settle_local(session, attempt, now)
            session.delete(job)
        else:
            job.run_after = now + timedelta(seconds=min(30, 2 ** (job.tries - 1)))
            job.lease_until = job.lease_id = None
        return True


def run_once(handlers: Mapping[str, JobHandler], clock: Callable[[], datetime] = utcnow) -> bool:
    now = clock()
    lease = claim(now, kinds=list(handlers))
    if lease is None:
        return False
    try:
        if lease.tries > MAX_TRIES:
            fail(lease, clock)
        else:
            apply = handlers[lease.kind](lease.attempt_id, lease.revision, now)
            complete(lease, apply, clock)
    except Exception:
        # Provider output or database parameters may contain private material.
        fail(lease, clock)
    return True
