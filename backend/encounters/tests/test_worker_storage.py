from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from sqlalchemy import select

from app import jobs, retention
from app.db import transaction
from app.models import Attempt, DisclosureEvent, EventReceipt, Job, Review, Turn
from avelius_contracts.examples import example
from attempt_helpers import make_attempt, now, owner_records
from uuid import UUID


def queue(owner, stamp, **values):
    with transaction() as session:
        a = make_attempt(session, owner, transcript_revision=1, **values)
        jobs.enqueue(session, a.id, "review", 1, stamp)
        return a.id


def test_two_claimants_stale_holder_and_reclaim():
    stamp = now()
    with owner_records() as owner:
        aid = queue(owner, stamp)
        barrier = Barrier(2)
        def next_job(_):
            barrier.wait(timeout=5)
            return jobs.claim(stamp)
        with ThreadPoolExecutor(2) as pool:
            leases = list(pool.map(next_job, range(2)))
        assert leases.count(None) == 1
        first = next(v for v in leases if v)
        assert jobs.claim(stamp + jobs.LEASE_TIME / 2) is None
        later = stamp + jobs.LEASE_TIME
        second = jobs.claim(later)
        assert first.id != second.id and second.tries == 2
        assert not jobs.complete(first, lambda s: s.get(Attempt, aid).__setattr__("review_reason", "stale"), later)
        assert not jobs.fail(first, later)
        assert jobs.complete(second, lambda s: setattr(s.get(Attempt, aid), "review_reason", "done"), later)
        with transaction() as session:
            assert session.get(Attempt, aid).review_reason == "done"
            assert session.get(Job, (aid, "review", 1)) is None


def test_rollback_result_and_future_backoff():
    stamp = now()
    with owner_records() as owner:
        aid = queue(owner, stamp)
        calls = []
        def handler(attempt_id, revision, at):
            def apply(session):
                session.get(Attempt, attempt_id).review_reason = "done"
                session.flush()
                calls.append(at)
                if len(calls) == 1:
                    raise RuntimeError("transient")
            return apply
        assert jobs.run_once({"review": handler}, lambda: stamp)
        with transaction() as session:
            job = session.get(Job, (aid, "review", 1))
            assert job.lease_id is None and job.run_after > stamp
            assert session.get(Attempt, aid).review_reason is None
        assert not jobs.run_once({"review": handler}, lambda: stamp)
        assert jobs.run_once({"review": handler}, lambda: stamp + timedelta(seconds=1))
        assert not jobs.run_once({"review": handler}, lambda: stamp + timedelta(hours=1))
        assert len(calls) == 2


def test_superseded_revision_cannot_write_or_fail_current_review():
    stamp = now()
    with owner_records() as owner:
        aid = queue(owner, stamp)
        lease = jobs.claim(stamp)
        with transaction() as session:
            session.get(Attempt, aid).transcript_revision += 1
        assert not jobs.complete(lease, lambda s: setattr(s.get(Attempt, aid), "review_reason", "stale"), stamp)
        with transaction() as session:
            assert session.get(Attempt, aid).review_reason is None
            assert session.get(Job, (aid, "review", 1)) is None


def test_retry_cap():
    stamp = now()
    with owner_records() as owner:
        aid = queue(owner, stamp)
        for i in range(jobs.MAX_TRIES):
            lease = jobs.claim(stamp + timedelta(minutes=i))
            assert lease.tries == i + 1
            assert jobs.fail(lease, stamp + timedelta(minutes=i))
        assert jobs.claim(stamp + timedelta(days=1)) is None
        with transaction() as session:
            assert session.get(Attempt, aid).review_status == "failed"
            jobs.enqueue(session, aid, "review", 1, stamp)
        assert jobs.claim(stamp).tries == 1


def test_provider_managed_retention_and_cascades(monkeypatch):
    stamp = now()
    monkeypatch.setenv("AVELIUS_RETENTION_DAYS", "3")
    assert retention.retention_days() == 3
    with owner_records() as owner, transaction() as session:
        old = make_attempt(session, owner, created_at=stamp - timedelta(days=4))
        young = make_attempt(session, owner, created_at=stamp)
        ids = (old.id, young.id)
        for a in (old, young):
            t = Turn(attempt_id=a.id, speaker="patient", start_ms=0, text="Test", finality="final", delivery="played")
            session.add(t)
            session.flush()
            session.add(DisclosureEvent(attempt_id=a.id, fact_id=UUID(a.bundle["facts"][0]["id"]),
                                        state="permitted", patient_turn_id=t.id, at_ms=0))
            session.add(EventReceipt(attempt_id=a.id, source="provider", event_key="test"))
            content = example("review")
            content.update(summary_evidence=[], objectives=[], moments=[])
            session.add(Review(attempt_id=a.id, transcript_revision=1, content=content))
            jobs.enqueue(session, a.id, "close", 0, stamp)
        session.commit()
        retention.maintain(stamp)
        with transaction() as reader:
            assert reader.get(Attempt, ids[0]) is None and reader.get(Attempt, ids[1])
            for model in (Turn, DisclosureEvent, EventReceipt, Review, Job):
                assert reader.scalar(select(model).where(model.attempt_id == ids[0])) is None
                assert reader.scalar(select(model).where(model.attempt_id == ids[1]))


def test_secret_expiry_is_independent_of_attempt_expiry():
    stamp = now()
    with owner_records() as owner, transaction() as session:
        a = make_attempt(session, owner, join_secret_enc=b"encrypted", join_expires_at=stamp)
        aid = a.id
        session.commit()
        retention.maintain(stamp)
        with transaction() as reader:
            assert reader.get(Attempt, aid).join_secret_enc is None


def test_completion_checks_lease_after_waiting_for_parent_lock():
    stamp = now()
    with owner_records() as owner:
        aid = queue(owner, stamp)
        lease = jobs.claim(stamp)
        barrier = Barrier(2)
        current = [stamp]
        def commit():
            barrier.wait(timeout=5)
            return jobs.complete(lease, lambda s: setattr(s.get(Attempt, aid), "review_reason", "late"),
                                 lambda: current[0])
        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction() as session:
                session.get(Attempt, aid, with_for_update=True)
                future = pool.submit(commit)
                barrier.wait(timeout=5)
                current[0] = stamp + jobs.LEASE_TIME
            assert not future.result(timeout=5)
        with transaction() as session:
            assert session.get(Attempt, aid).review_reason is None
            assert session.get(Job, (aid, "review", 1))
