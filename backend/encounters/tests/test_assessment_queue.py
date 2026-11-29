from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete

from avelius_contracts.examples import example_v2
from app import assessment_jobs as queue
from app.db import transaction, utcnow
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


def test_unlimited_review_budget_counts_reserved_requests(attempt, monkeypatch):
    from app.models_v2 import PathWorkerState

    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "openai")
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS", "unlimited")
    change(attempt, ended=True)
    now = utcnow()
    key = f"responses:{now.date()}"
    with transaction() as session:
        prior = session.get(PathWorkerState, key)
        before = prior.count if prior else 0
    lease = queue.claim(now + timedelta(seconds=2))
    assert queue.prepare(lease, lambda: now + timedelta(seconds=2)).attempt_id == attempt
    with transaction() as session:
        assert session.get(PathWorkerState, key).count == before + 2


def test_daily_budget_blocks_provider_call(attempt, monkeypatch):
    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "openai")
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS", "1")
    change(attempt, ended=True)
    assert queue.run_once(reviewer=lambda _: pytest.fail("budget exceeded"))
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert row.review_reason == "review_budget" and row.review_status == "failed"


def test_review_subject_budget_rolls_back_global_reservation(monkeypatch):
    from types import SimpleNamespace

    from app.models_v2 import PathWorkerState

    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "openai")
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS", "4")
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS_PER_SUBJECT", "2")
    stamp = utcnow() + timedelta(days=92)
    key = f"responses:{stamp.date()}"
    first, second = (SimpleNamespace(owner_sub=str(uuid4())) for _ in range(2))
    job = SimpleNamespace(kind="review")
    try:
        with transaction() as session:
            assert queue._reserve(session, first, job, stamp)
        with pytest.raises(queue.AssessmentError), transaction() as session:
            queue._reserve(session, first, job, stamp)
        with transaction() as session:
            assert session.get(PathWorkerState, key).count == 2
            assert queue._reserve(session, second, job, stamp)
        with transaction() as session:
            assert session.get(PathWorkerState, key).count == 4
    finally:
        with transaction() as session:
            session.execute(delete(PathWorkerState).where(PathWorkerState.key.like(key + "%")))


def test_educator_and_owner_retry_one_failed_review_without_new_attempt(attempt):
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from app.main import app
    from app.models_v2 import PathJob
    from test_path_attempts import path_token

    change(attempt, ended=True)
    with transaction() as session:
        a = session.get(PathAttempt, attempt)
        owner, path_id = a.owner_sub, a.path_id
        a.review_status, a.review_reason = "failed", "review_refused"
        session.execute(delete(PathJob).where(PathJob.attempt_id == attempt))
    url = f"/v2/attempts/{attempt}/review/retry"
    with TestClient(app) as client:
        assert client.post(url, headers=path_token("other-learner", paths=[path_id])).status_code == 404
        assert client.post(url, headers=path_token("other-educator","educator")).status_code == 404
        callers = [path_token(owner, paths=[path_id]), path_token("teacher", "educator", [path_id])]
        with ThreadPoolExecutor(2) as workers:
            results = list(workers.map(lambda headers: client.post(url, headers=headers), callers))
        for res in results:
            assert res.status_code == 200
            assert res.json()["attempt"]["id"] == str(attempt)
            assert res.json()["attempt"]["review_status"] == "preparing" and res.json()["review"] is None
        with transaction() as session:
            assert session.scalar(select(func.count()).select_from(PathJob).where(PathJob.attempt_id == attempt)) == 1
            assert session.get(PathAttempt, attempt).transcript_revision == 1


def test_retry_keeps_previews_private_and_withholds_active_exam_feedback():
    from fastapi.testclient import TestClient

    from app.main import app
    from test_path_attempts import path_token

    stamp = utcnow()
    source = example_v2("bundle")
    exam_brief = dict(example_v2("exam_brief"), patient_name=source["actor"]["name"])
    preview, exam = uuid4(), uuid4()
    source["step_id"] = exam_brief["step_id"]
    source["brief"] = exam_brief
    with transaction() as session:
        for aid, mode in ((preview, "preview"), (exam, "exam")):
            pub = source["publication_id"] if mode == "exam" else None
            pin = dict(source, publication_id=pub, brief=dict(exam_brief, publication_id=pub))
            session.add(PathAttempt(id=aid, path_id=UUID(pin["path_id"]), publication_id=UUID(pub) if pub else None,
                        step_id=UUID(pin["step_id"]), pin=pin, mode=mode, draft_revision=1,
                        owner_sub="author" if mode == "preview" else "student", start_key=uuid4(),
                        phase="active", created_at=stamp, started_at=stamp))
    try:
        with TestClient(app) as client:
            def retry(aid, sub, role):
                return client.post(f"/v2/attempts/{aid}/review/retry", headers=path_token(sub,role,[source["path_id"]]))
            assert retry(preview, "peer-educator", "educator").status_code == 404
            assert retry(preview, "author", "learner").status_code == 404
            assert retry(preview, "author", "educator").status_code == 409
            response = retry(exam, "teacher", "educator")
            assert response.status_code == 409 and response.json()["error"]["code"] == "call_active"
            change(exam, ended=True)
            with transaction() as session:
                session.get(PathAttempt, exam).review_status = "failed"
            assert retry(exam, "teacher", "educator").json()["attempt"]["review_status"] == "preparing"
    finally:
        with transaction() as session:
            session.execute(delete(PathAttempt).where(PathAttempt.id.in_([preview,exam])))


@pytest.mark.parametrize(("phase", "reason", "expected_review"), [
    ("active", "ended_by_student", True),
    ("active", "interrupted", False),
    ("joining", "ended_by_student", False),
])
def test_exam_criteria_require_explicit_connected_completion_even_without_speech(
        monkeypatch, phase, reason, expected_review):
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from app import assessment
    from app.main import app
    from app.models_v2 import PathJob, PathWorkerState
    from test_path_attempts import path_token

    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "openai")
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS", "0")
    monkeypatch.setattr(assessment, "_responses", lambda *args: pytest.fail("Unexpected provider request"))
    source = example_v2("bundle")
    brief = dict(example_v2("exam_brief"), patient_name=source["actor"]["name"])
    marker = "FICTIONAL_PRIVATE_EXAM_CRITERION"
    source["assessment"]["objectives"][0]["demonstrated"] = marker
    source.update(step_id=brief["step_id"], brief=brief)
    stamp, aid, owner = utcnow(), uuid4(), str(uuid4())
    with transaction() as session:
        session.add(PathAttempt(id=aid, owner_sub=owner, start_key=uuid4(), pin=source, mode="exam",
            path_id=UUID(source["path_id"]), publication_id=UUID(source["publication_id"]), step_id=UUID(brief["step_id"]),
            draft_revision=1, phase=phase, created_at=stamp, started_at=stamp if phase=="active" else None))
        counter = select(func.sum(PathWorkerState.count)).where(PathWorkerState.key.like("responses:%"))
        before = session.scalar(counter)

    headers = path_token(owner, paths=[source["path_id"]])
    url = f"/v2/attempts/{aid}"
    try:
        with TestClient(app) as client:
            assert marker not in client.get(url, headers=headers).text
            ended = client.post(url+"/end", headers=headers, json={"reason":reason}).json()
            assert ended["transcript_status"] == "unavailable"
            if expected_review:
                assert ended["review_status"] == "preparing"
                assert queue.run_once()
                detail = client.get(url, headers=headers).json()
                result = detail["review"]
                assert detail["attempt"]["review_status"] == "available" and result["transcript_revision"] == 0
                assert result["score_percent"] is None and result["rating"] is None and result["assessable_count"] == 0
                assert all(r["status"] == "cannot_assess" and not r["evidence"] for r in result["objectives"])
                assert result["criteria"][0]["demonstrated"] == marker
            else:
                assert ended["review_status"] == "unavailable" and ended["review_reason"] == "exam_incomplete"
                # A retained earlier review and a late transcript cannot unlock an interrupted exam.
                with transaction() as session:
                    a = session.get(PathAttempt, aid)
                    a.transcript_revision, a.review_status = 1, "available"
                    session.add(PathReview(attempt_id=aid, revision=1, content=example_v2("review")))
                assert client.get(url, headers=headers).json()["review"] is None
                assert client.post(url+"/review/retry", headers=headers).json()["review"] is None
                change(aid, correction=True)
                assert client.get(url, headers=headers).json()["attempt"]["review_reason"] == "exam_incomplete"
                with transaction() as session:
                    assert session.scalar(select(PathJob).where(PathJob.attempt_id == aid)) is None
            assert client.get(url, headers=path_token("peer", paths=[source["path_id"]])).status_code == 404
            with transaction() as session:
                assert session.scalar(counter) == before
    finally:
        with transaction() as session:
            session.execute(delete(PathAttempt).where(PathAttempt.id == aid))
