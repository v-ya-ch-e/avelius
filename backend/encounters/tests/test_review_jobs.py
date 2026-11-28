from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from avelius_contracts.access import Claims, install, user_auth
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import attempts, jobs, review
from app.db import transaction
from app.models import Attempt, Job, Review, Turn
from attempt_helpers import make_attempt, now, owner_records
from review_samples import CLOSED, OPEN


def client_for(owner):
    app = FastAPI()
    install(app)
    app.include_router(attempts.router)
    app.include_router(review.router)
    app.dependency_overrides[user_auth] = lambda: Claims(sub=owner, role="learner", case_ids=(UUID(int=1),))
    return TestClient(app)


def ended(owner, stamp, *, text=OPEN, enqueue=True):
    with transaction() as session:
        attempt = make_attempt(session, owner, created_at=stamp-timedelta(minutes=4),
                               started_at=stamp-timedelta(minutes=3), ended_at=stamp, phase="ended",
                               outcome="ended_by_student", transcript_status="complete" if text else "partial",
                               transcript_revision=1, review_status="preparing")
        turn_id = uuid4()
        if text:
            session.add(Turn(id=turn_id, attempt_id=attempt.id, speaker="student", start_ms=500,
                             text=text, finality="final", delivery="captured", verified_prefix_chars=len(text)))
        if enqueue:
            jobs.enqueue(session, attempt.id, "review", 1, stamp)
        return attempt.id, turn_id


def test_late_correction_during_generation_suppresses_stale_commit(monkeypatch):
    with owner_records() as owner:
        stamp = now()
        aid, tid = ended(owner, stamp)
        client = client_for(owner)
        paused, release = Barrier(2), Barrier(2)
        original = review.generate_candidate

        def slow_generator(snapshot, *, complete):
            if snapshot.revision == 1:
                paused.wait(timeout=5)
                release.wait(timeout=5)
            return original(snapshot, complete=complete)

        monkeypatch.setattr(review, "generate_candidate", slow_generator)
        handlers = {"review": review.review_handler}
        with ThreadPoolExecutor() as executor:
            task = executor.submit(jobs.run_once, handlers, lambda: stamp)
            paused.wait(timeout=5)
            with transaction() as session:
                attempt = session.get(Attempt, aid, with_for_update=True)
                turn = session.get(Turn, tid)
                turn.text, turn.verified_prefix_chars = CLOSED, len(CLOSED)
                attempt.transcript_revision = 2
                attempt.review_status = "preparing"
                jobs.enqueue(session, aid, "review", 2, stamp)
            release.wait(timeout=5)
            assert task.result(timeout=5)
        before = client.get(f"/v1/attempts/{aid}").json()
        assert before["review"] is None and before["attempt"]["phase"] == "ended"
        assert jobs.run_once(handlers, lambda: stamp)
        ready = client.get(f"/v1/attempts/{aid}").json()
        assert ready["review"]["transcript_revision"] == 2
        assert ready["review"]["objectives"][0]["evidence"] == [{"turn_id": str(tid), "quote": CLOSED}]
        with transaction() as session:
            assert session.get(Review, (aid, 1)) is None
            assert session.get(Job, (aid, "review", 1)) is None


@pytest.mark.parametrize("behavior", ["timeout", "invalid"])
def test_invalid_or_timed_out_review_retries_same_attempt(monkeypatch, behavior):
    with owner_records() as owner:
        stamp = now()
        aid, tid = ended(owner, stamp)
        client = client_for(owner)
        uri = f"/v1/attempts/{aid}/review/retry"
        handlers = {"review": review.review_handler}
        monkeypatch.setenv("REVIEW_FIXTURE_BEHAVIOR", behavior)
        for i in range(jobs.MAX_TRIES):
            assert jobs.run_once(handlers, lambda: stamp + timedelta(minutes=i))
        detail = client.get(f"/v1/attempts/{aid}").json()
        assert detail["attempt"]["review_status"] == "failed" and detail["review"] is None
        with transaction() as session:
            assert session.get(Turn, tid).text == OPEN
        monkeypatch.delenv("REVIEW_FIXTURE_BEHAVIOR")
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: client.post(uri), range(2)))
        assert [r.status_code for r in results] == [202, 202]
        with transaction() as session:
            assert session.scalar(select(func.count()).select_from(Job).where(Job.attempt_id == aid)) == 1
        assert jobs.run_once(handlers, lambda: stamp + timedelta(minutes=10))
        assert client.post(uri).status_code == 200
        assert client_for("other").post(uri).status_code == 404
        with transaction() as session:
            assert session.scalar(select(func.count()).select_from(Attempt).where(Attempt.owner_sub == owner)) == 1
            assert session.scalar(select(func.count()).select_from(Review).where(Review.attempt_id == aid)) == 1
            assert session.get(Attempt, aid).provider_conversation_id is None


def test_abandoned_lease_reclaimed_and_only_new_worker_publishes():
    with owner_records() as owner:
        stamp = now()
        aid, _ = ended(owner, stamp)
        abandoned = jobs.claim(stamp)
        late = review.review_handler(aid, 1, stamp)
        later = stamp + jobs.LEASE_TIME + timedelta(seconds=1)
        assert jobs.run_once({"review": review.review_handler}, lambda: later)
        assert not jobs.complete(abandoned, late, later)
        with transaction() as session:
            assert session.get(Review, (aid, 1)).generated_at == later


def test_no_assessable_turns_and_live_retry_are_ineligible():
    with owner_records() as owner:
        stamp = now()
        aid, _ = ended(owner, stamp, text=None)
        assert jobs.run_once({"review": review.review_handler}, lambda: stamp)
        client = client_for(owner)
        detail = client.get(f"/v1/attempts/{aid}").json()
        assert detail["review"] is None
        assert detail["attempt"]["review_reason"] == "no_usable_transcript"
        assert client.post(f"/v1/attempts/{aid}/review/retry").status_code == 409
        with transaction() as session:
            live = make_attempt(session, owner).id
        assert client.post(f"/v1/attempts/{live}/review/retry").status_code == 409
