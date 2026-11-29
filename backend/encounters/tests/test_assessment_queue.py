from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete

from avelius_contracts.examples import example_v2
from app import assessment_jobs as queue
from app.db import transaction, utcnow
from app.models_v2 import PathAttempt, PathObservation, PathReview, TranscriptSnapshot


@pytest.fixture
def attempt(monkeypatch, request):
    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "fixture")
    pin = example_v2("bundle")
    settings = getattr(request, "param", {})
    pin["reviewer_policy_version"] = settings.get("reviewer_policy_version", pin["reviewer_policy_version"])
    if "objective_count" in settings:
        pin["assessment"]["objectives"] = pin["assessment"]["objectives"][:settings["objective_count"]]
        pin["brief"]["objectives"] = pin["brief"]["objectives"][:settings["objective_count"]]
    now, aid = utcnow(), uuid4()
    with transaction() as session:
        session.add(PathAttempt(id=aid, owner_sub=str(uuid4()), start_key=uuid4(), pin=pin, mode="practice",
            path_id=UUID(pin["path_id"]), publication_id=UUID(pin["publication_id"]), step_id=UUID(pin["step_id"]),
            draft_revision=pin["draft_revision"], phase="active", created_at=now, started_at=now,
            transcript_status="complete", live_progress=True))
    try:
        yield aid
    finally:
        with transaction() as session:
            session.execute(delete(PathAttempt).where(PathAttempt.id == aid))


def change(aid, *, ended=False, words="Walk me through a normal working week.", correction=True, turns=None):
    with transaction() as session:
        row = session.get(PathAttempt, aid, with_for_update=True)
        if correction:
            row.transcript_revision += 1
            session.add(TranscriptSnapshot(attempt_id=aid, revision=row.transcript_revision, turns=turns if turns is not None else [{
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


def test_final_review_waits_for_media_and_uses_late_transcript(attempt):
    from app import attempts_v2

    epoch = 1
    change(attempt, words="Hello.")
    with transaction() as session:
        row = session.get(PathAttempt, attempt, with_for_update=True)
        row.provider_id, row.media_epoch = "fixture-draining", epoch
        row.closure, row.binding_intent_at = "open", row.started_at
        attempts_v2._finish(session, row, "interrupted", utcnow())
    assert queue.claim(utcnow(), "review") is None

    change(attempt, words="Walk me through a normal working week.")
    assert queue.claim(utcnow(), "review") is None
    attempts_v2.mark_closed(attempt, epoch, confirmed=False)

    assert queue.run_once(kind="review")
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        result = queue.current_review(session, row)
        assert result.transcript_revision == 2 and result.score_percent == 100
        assert row.outcome == "interrupted" and row.closure == "unconfirmed"


def test_final_review_does_not_wait_forever_for_lost_media(attempt):
    from app import attempts_v2

    with transaction() as session:
        row = session.get(PathAttempt, attempt, with_for_update=True)
        row.provider_id, row.media_epoch = "fixture-lost", 1
        row.closure, row.binding_intent_at = "open", row.started_at
        attempts_v2._finish(session, row, "interrupted", utcnow())
        assert row.review_status == "preparing"

    assert queue.claim(utcnow(), "review") is None
    assert queue.run_once(lambda: utcnow() + queue.MEDIA_SETTLE_GRACE, kind="review")
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert row.review_status == "unavailable" and row.review_reason == "no_usable_transcript"
        assert row.closure == "closing"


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


def test_final_result_survives_lease_expiry_until_reclaimed(attempt):
    change(attempt, ended=True)
    now = utcnow()
    lease = queue.claim(now, "review")
    sample = queue.prepare(lease, lambda: now)
    late = lambda: now + queue.LEASE_TIME + timedelta(seconds=1)
    assert queue.finish(lease, late, content=queue.evaluate(sample))
    assert queue.claim(late(), "review") is None
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert queue.current_review(session, row).score_percent == 100


@pytest.mark.parametrize("reason", ["review_timeout", "invalid_review", "review_provider_unavailable"])
def test_final_review_failure_retry_policy(attempt, reason):
    change(attempt, ended=True)
    now = utcnow()

    def fail(_):
        raise queue.AssessmentError(reason)

    assert queue.run_once(lambda: now, reviewer=fail, kind="review")
    later = lambda: now + timedelta(seconds=2)
    if reason == "review_provider_unavailable":
        assert queue.run_once(later, reviewer=fail, kind="review")
    assert not queue.run_once(later, reviewer=fail, kind="review")
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert (row.review_status, row.review_reason) == ("failed", reason)


def test_pending_recap_uses_current_verified_dialogue_and_survives_failure(attempt):
    from fastapi.testclient import TestClient

    from app.main import app
    from test_path_attempts import path_token

    def turn(speaker, text, delivery, start_ms):
        return {"id": str(uuid4()), "speaker": speaker, "text": text, "delivery": delivery,
                "start_ms": start_ms, "finality": "final", "verified_prefix_chars": len(text)}

    question = turn("student", "Is that what you want from this conversation?", "captured", 92000)
    answer = turn("patient", "I want to make sure I'm okay.", "played", 96000)
    provisional = {**turn("patient", "I was going to mention another concern.", "played", 97000),
                   "finality": "provisional"}
    change(attempt, ended=True, turns=[question, answer, provisional])
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        row.transcript_status = "partial"
        headers = path_token(row.owner_sub, paths=[row.path_id])
    route = f"/v2/attempts/{attempt}"
    with TestClient(app) as api:
        pending = api.get(route, headers=headers).raise_for_status().json()
        assert pending["attempt"]["review_status"] == "preparing" and pending["review"] is None
        recap = pending["recap"]
        assert recap["transcript_revision"] == 1
        assert "saved part" in recap["summary"]
        assert "they want to make sure they’re okay" in recap["summary"]
        assert question["text"] not in recap["summary"]
        assert provisional["text"] not in recap["summary"]

        now = utcnow()
        assert queue.finish(queue.claim(now, "review"), lambda: now, error="review_timeout")
        failed = api.get(route, headers=headers).raise_for_status().json()
        assert failed["attempt"]["review_status"] == "failed" and failed["review"] is None
        assert failed["recap"] == recap
        assert api.post(route + "/review/retry", headers=headers).raise_for_status().json()["recap"] == recap

        corrected = {**answer, "text": "I need help understanding why I feel tired."}
        corrected["verified_prefix_chars"] = len(corrected["text"])
        change(attempt, ended=True, turns=[question, corrected])
        pending = api.get(route, headers=headers).raise_for_status().json()["recap"]
        assert pending["transcript_revision"] == 2 and "why they feel tired" in pending["summary"]
        assert "make sure" not in pending["summary"]

        assert queue.run_once(kind="review")
        final = api.get(route, headers=headers).raise_for_status().json()
        assert final["review"]["transcript_revision"] == 2 and final["recap"] is None
        assert final["review"]["summary"] == pending["summary"]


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


@pytest.mark.parametrize("limit, expected", [(16, False), (32, True)])
def test_late_practice_action_uses_remaining_observation_budget(attempt, monkeypatch, limit, expected):
    monkeypatch.setenv("AVELIUS_OBSERVATIONS_PER_CALL", str(limit))
    clock = lambda: utcnow() + timedelta(seconds=5)
    turns = []
    for index in range(18):
        text = "Walk me through a normal working week." if index == 17 else "I see."
        turns.append({"id": str(uuid4()), "speaker": "student", "text": text,
                      "delivery": "captured", "start_ms": index * 9000,
                      "finality": "final", "verified_prefix_chars": len(text)})
        change(attempt, turns=turns)
        assert queue.run_once(clock, kind="observe")

    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert row.observation_calls == min(18, limit)
        marked = queue.live_progress._marks(session, row)
        objective_id = row.pin["assessment"]["objectives"][0]["id"]
        assert (marked.get(objective_id, {}).get("status") == "demonstrated") is expected


def test_transient_provider_error_retries_live_observation(attempt):
    change(attempt)
    now = utcnow() + queue.OBSERVATION_DELAY

    def unavailable(_):
        raise queue.AssessmentError("review_provider_unavailable")

    assert queue.run_once(lambda: now, observer=unavailable, kind="observe")
    assert queue.run_once(lambda: now + timedelta(seconds=2), kind="observe")
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert row.observation_calls == 2
        assert queue.live_progress._marks(session, row)


def test_live_jobs_wait_for_provisional_changes_to_settle(attempt):
    def turn(text, start_ms, finality):
        return {"id": str(uuid4()), "speaker": "student", "text": text, "delivery": "captured",
                "start_ms": start_ms, "finality": finality, "verified_prefix_chars": len(text)}

    earlier = turn("Hello.", 0, "final")
    question = turn("Walk me through a normal working week.", 1700, "final")
    clock = lambda: utcnow() + timedelta(seconds=5)
    change(attempt, turns=[earlier, question])
    assert queue.run_once(clock, kind="observe")

    provisional = {**question, "finality": "provisional"}
    change(attempt, turns=[earlier, provisional])
    assert not queue.run_once(clock, kind="observe")
    revised_text = "Is your routine the same every day?"
    corrected = {**question, "text": revised_text, "verified_prefix_chars": len(revised_text)}
    change(attempt, turns=[earlier, corrected])
    assert queue.run_once(clock, kind="observe")
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        assert row.observation_calls == 2
        assert row.transcript_revision == 3
        marks = session.get(PathObservation, (attempt, 3)).content["marks"]
        assert [mark["status"] for mark in marks.values()] == ["partly_demonstrated"]


@pytest.mark.parametrize("attempt", [{"objective_count": 1}], indirect=True)
def test_live_progress_keeps_evidence_across_appends_and_retracts_corrections(attempt):
    from fastapi.testclient import TestClient

    from app import live_progress
    from app.main import app
    from test_path_attempts import path_token

    def turn(text, start_ms, speaker="student", delivery="captured"):
        return {"id": str(uuid4()), "speaker": speaker, "text": text, "delivery": delivery,
                "start_ms": start_ms, "finality": "final", "verified_prefix_chars": len(text)}

    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        obj = row.pin["assessment"]["objectives"][0]
        owner, path_id = row.owner_sub, row.path_id
    headers = path_token(owner, paths=[path_id])
    route = f"/v2/attempts/{attempt}/live-progress"
    partial = turn("Is your routine the same every day?", 0)
    missed = turn("", 1200, "patient", "partial")
    heard = turn("My shifts change.", 1400, "patient", "played")
    full = turn("Walk me through a normal working week.", 2400)
    clock = lambda: utcnow() + timedelta(seconds=3)

    with TestClient(app) as client:
        def result(revision, status):
            assert client.get(route, headers=headers).raise_for_status().json() == {
                "revision": revision, "objectives": [{"id": obj["id"], "label": obj["public_focus"], "status": status}]}

        assert client.get(route, headers=path_token("peer", paths=[path_id])).status_code == 404
        assert client.get(route, headers=path_token("educator", "educator", [path_id])).status_code == 404
        result(0, "pending")
        change(attempt, turns=[partial])
        change(attempt, turns=[partial, missed])
        assert queue.claim(clock(), "review") is None
        lease = queue.claim(clock(), "observe")
        # Unplayed output is ignored and does not replace the fixed coalescing deadline.
        sample = queue.prepare(lease, clock)
        assert lease.revision == 1 and sample.revision == 2
        assert sample.assessable_turns()[0]["id"] == partial["id"] and len(sample.assessable_turns()) == 1
        change(attempt, turns=[partial, missed, heard])
        queue.finish(lease, clock, content=queue.observe(sample), observed_revision=sample.revision)
        result(3, "partly_demonstrated")

        change(attempt, turns=[partial, missed, heard, full])
        assert queue.run_once(lambda: clock() + queue.OBSERVATION_DELAY)
        result(4, "demonstrated")
        with transaction() as session:
            assert live_progress.all_demonstrated(session, session.get(PathAttempt, attempt, with_for_update=True))

        corrected = {**partial, "text": "Hello.", "verified_prefix_chars": 6}
        change(attempt, turns=[corrected, missed, heard, full])
        result(5, "pending")
        with transaction() as session:
            assert not live_progress.all_demonstrated(session, session.get(PathAttempt, attempt, with_for_update=True))
        assert queue.run_once(clock)
        result(5, "demonstrated")
        change(attempt, ended=True, correction=False)
        assert client.get(route, headers=headers).status_code == 404
        assert queue.run_once(clock, kind="review")
        assert client.get(route.rsplit("/", 1)[0], headers=headers).json()["review"]["score_percent"] == 100


@pytest.mark.parametrize("attempt", [{"reviewer_policy_version": "communication-v2/gpt-6.2-astra"}], indirect=True)
def test_live_observer_uses_luna_and_validates_confirmed_speech(attempt, monkeypatch):
    import json

    import httpx

    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "openai")
    monkeypatch.setenv("AVELIUS_REVIEW_MODELS", "gpt-6-luna,gpt-6.2-astra")
    monkeypatch.setenv("AVELIUS_OPENAI_PROJECT_VERIFIED", "1")
    monkeypatch.setenv("OPENAI_REVIEW_API_KEY", "fictional-tests-only")
    change(attempt)
    clock = lambda: utcnow() + timedelta(seconds=3)
    lease = queue.claim(clock())
    monkeypatch.setenv("AVELIUS_LIVE_REVIEW_DAILY_REQUESTS", "100000")
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS", "0")
    sample = queue.prepare(lease, clock)
    request_count = 0

    def respond(request):
        nonlocal request_count
        request_count += 1
        body = json.loads(request.content)
        assert body["model"] == "gpt-6-luna" and body["reasoning"] == {"effort": "none"}
        assert body["store"] is False and body["text"]["format"]["name"] == "live_objective_evidence"
        payload = json.loads(body["input"])
        turn = payload["turns"][0]
        citation = {"speaker": turn["speaker"], "quote": turn["text"], "turn_id": turn["id"]}
        results = [dict(objective_id=obj["id"], status="demonstrated", action=citation,
                        opportunity=None, confirmation=None) for obj in payload["objectives"]]
        results[1]["confirmation"] = {"speaker": "patient", "quote": "Usually", "turn_id": str(uuid4())}
        results[2]["action"] = {**citation, "quote": "This was never said."}
        payload = {"results": results}
        if "disclosures" in body["text"]["format"]["schema"]["properties"]:
            payload["disclosures"] = []
        part = {"type": "output_text", "text": json.dumps(payload)}
        return httpx.Response(200, json={"status": "completed", "output": [{"type": "message", "content": [part]}]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        results = queue.observe(sample, client)
    assert request_count == 1 and [result["objective_id"] for result in results] == [sample.objectives[0]["id"]]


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


@pytest.mark.parametrize("attempt", [{"reviewer_policy_version": "communication-v2/test-model"}], indirect=True)
def test_retry_recovers_partial_review_on_same_attempt_and_revision(attempt, monkeypatch):
    import json

    import httpx
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models_v2 import PathJob
    from test_path_attempts import path_token

    for key, value in {"AVELIUS_REVIEW_MODE": "openai", "AVELIUS_REVIEW_MODELS": "test-model",
                       "OPENAI_REVIEW_API_KEY": "fictional", "AVELIUS_OPENAI_PROJECT_VERIFIED": "1",
                       "AVELIUS_REVIEW_DAILY_REQUESTS": "unlimited"}.items():
        monkeypatch.setenv(key, value)
    words = [("student", "Walk me through a normal working week."), ("patient", "My shifts change a lot.")]
    words += [("student", "Can you tell me more?"), ("patient", "Some weeks I work evenings.")] * 12
    turns = [{"id": str(uuid4()), "speaker": speaker, "text": text, "start_ms": i * 100,
              "finality": "final", "verified_prefix_chars": len(text),
              "delivery": "played" if speaker == "patient" else "captured"}
             for i, (speaker, text) in enumerate(words)]
    change(attempt, ended=True, turns=turns)
    with transaction() as session:
        row = session.get(PathAttempt, attempt)
        owner, path_id = row.owner_sub, row.path_id
        row.transcript_status = "partial"
        row.review_status, row.review_reason = "failed", "invalid_opportunity"
        session.execute(delete(PathJob).where(PathJob.attempt_id == attempt))

    def respond(request):
        body = json.loads(request.content)
        payload = json.loads(body["input"])
        assert not payload["complete"] and len(payload["turns"]) == 26

        def cite(index):
            turn = payload["turns"][index]
            return {"turn_id": turn["id"], "speaker": turn["speaker"], "quote": turn["text"]}

        name = body["text"]["format"]["name"]
        if name == "call_recap":
            result = {"text": "You explored the patient’s work routine and asked for more detail. "
                              "Their shifts vary, and they work evenings some weeks.",
                      "evidence": [cite(i) for i in range(4)]}
        elif name == "call_recap_check":
            result = {"supported": True}
        else:
            judgments = [dict(objective_id=obj["id"], status="cannot_assess", action=None, opportunity=None,
                              confirmation=None) for obj in payload["objectives"]]
            judgments[0].update(status="demonstrated", action=cite(0))
            judgments[1].update(status="not_observed", action=cite(2), opportunity=cite(1))
            result = {"results": judgments, "disclosures": []}
        part = {"type": "output_text", "text": json.dumps(result)}
        return httpx.Response(200, json={"status": "completed", "output": [{"type": "message", "content": [part]}]})

    route = f"/v2/attempts/{attempt}"
    headers = path_token(owner, paths=[path_id])
    with TestClient(app) as api, httpx.Client(transport=httpx.MockTransport(respond)) as provider:
        assert api.get(route, headers=headers).json()["attempt"]["review_reason"] == "invalid_opportunity"
        queued = api.post(route + "/review/retry", headers=headers).raise_for_status().json()
        assert queued["attempt"]["review_status"] == "preparing"
        assert queue.run_once(reviewer=lambda sample: queue.evaluate(sample, provider))
        detail = api.get(route, headers=headers).raise_for_status().json()
        assert detail["attempt"]["id"] == str(attempt)
        assert detail["attempt"]["review_status"] == "available" and detail["attempt"]["review_reason"] is None
        review = detail["review"]
        assert review["transcript_revision"] == detail["attempt"]["transcript_revision"] == 1
        assert review["objectives"][0]["status"] == "demonstrated"
        assert review["objectives"][1]["status"] == "cannot_assess" and not review["objectives"][1]["evidence"]
        assert len(review["summary_evidence"]) == 4
        assert "they work evenings some weeks" in review["summary"]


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
