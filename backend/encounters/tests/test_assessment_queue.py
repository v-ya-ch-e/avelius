from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete

from avelius_contracts.examples import example_v2
from app import assessment_jobs as queue
from app.db import transaction
from app.jobs import utcnow
from app.models_v2 import PathAttempt, PathObservation, PathReview, TranscriptSnapshot


@pytest.fixture
def attempt(monkeypatch):
    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "fixture")
    pin = example_v2("bundle")
    now, aid = utcnow(), uuid4()
    with transaction() as session:
        session.add(PathAttempt(id=aid, owner_sub=str(uuid4()), start_key=uuid4(), pin=pin, mode="practice",
            path_id=UUID(pin["path_id"]), publication_id=UUID(pin["publication_id"]), step_id=UUID(pin["step_id"]),
            draft_revision=pin["draft_revision"], phase="active", created_at=now, started_at=now,
            transcript_status="complete"))
    try:
        yield aid
    finally:
        with transaction() as session:
            session.execute(delete(PathAttempt).where(PathAttempt.id == aid))


def change(aid, *, ended=False, words="Walk me through a normal working week.", correction=True):
    with transaction() as session:
        row = session.get(PathAttempt, aid, with_for_update=True)
        if correction:
            row.transcript_revision += 1
            session.add(TranscriptSnapshot(attempt_id=aid, revision=row.transcript_revision, turns=[{
                "id": str(uuid4()), "speaker": "student", "text": words, "delivery": "captured", "start_ms": 0,
                "finality": "final", "verified_prefix_chars": len(words)}]))
        if ended:
            row.phase, row.ended_at, row.outcome = "ended", utcnow(), "ended_by_student"
        queue.changed(session, row)


def test_superseded_observation_and_late_correction(attempt):
    change(attempt)
    clock = lambda: utcnow() + timedelta(seconds=3)
    lease = queue.claim(clock())
    assert lease.kind == "observe" and queue.prepare(lease, clock).revision == 1
    change(attempt, ended=True)
    assert not queue.finish(lease, clock, content={})
    final = queue.claim(clock())
    assert final.kind == "review"
    change(attempt, ended=True, words="Hello.")
    assert not queue.finish(final, clock, error="review_timeout")
    assert queue.run_once(clock)
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert row.review_status == "available" and row.transcript_revision == 3
        assert session.get(PathObservation, (attempt, 1)) is None
        assert session.get(PathReview, (attempt, 2)) is None
        assert queue.current_review(session, row).score_percent is None


def test_expired_worker_and_refusal_retry(attempt):
    change(attempt, ended=True)
    clock = lambda: utcnow() + queue.LEASE_TIME + timedelta(seconds=1)
    old = queue.claim(utcnow())
    fresh = queue.claim(clock())
    assert old.id != fresh.id and fresh.tries == 2
    assert not queue.finish(old, clock, content={})
    assert queue.finish(fresh, clock, error="review_refused")
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert row.review_status == "failed" and row.review_reason == "review_refused"
        assert queue.current_review(session, row) is None
        queue.changed(session, row)
        queue.changed(session, row)
    assert queue.run_once(clock)
    with transaction() as session:
        assert session.get(PathReview, (attempt, 1)).content["score_percent"] == 100


def test_observation_cap_preserves_final(attempt, monkeypatch):
    monkeypatch.setenv("AVELIUS_OBSERVATIONS_PER_CALL", "0")
    clock = lambda: utcnow() + timedelta(seconds=5)
    change(attempt)
    assert queue.run_once(clock)
    change(attempt, ended=True, correction=False)
    assert queue.run_once(clock)
    with transaction() as session:
        assert session.get(PathObservation, (attempt, 1)) is None
        assert session.get(PathReview, (attempt, 1))
        assert session.get(PathAttempt, attempt).observation_calls == 0


def test_daily_budget_blocks_provider_call(attempt, monkeypatch):
    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "openai")
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS", "1")
    change(attempt, ended=True)
    assert queue.run_once(reviewer=lambda _: pytest.fail("budget exceeded"))
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert row.review_reason == "review_budget" and row.review_status == "failed"
