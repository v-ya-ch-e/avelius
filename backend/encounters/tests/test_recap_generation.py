import json
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256

import httpx
import pytest
from sqlalchemy import delete

from app import assessment_jobs as queue
from app.assessment import evaluate
from app.db import transaction, utcnow
from app.models_v2 import PathAttempt, PathWorkerState
from test_assessment_queue import attempt, change
from test_path_assessment import sample


@pytest.fixture
def review_provider(monkeypatch):
    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "openai")
    monkeypatch.setenv("AVELIUS_REVIEW_MODELS", "gpt-6-luna")
    monkeypatch.setenv("OPENAI_REVIEW_API_KEY", "fictional")
    monkeypatch.setenv("AVELIUS_OPENAI_PROJECT_VERIFIED", "1")


def provider_response(body):
    return httpx.Response(200, json={"status": "completed", "output": [{
        "type": "message", "content": [{"type": "output_text", "text": json.dumps(body)}],
    }]})


def citation(turn):
    return {"turn_id": turn["id"], "speaker": turn["speaker"], "quote": turn["text"]}


def test_partial_practice_recaps_substance_and_suggests_public_goal(monkeypatch):
    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "fixture")
    data = sample(0, [
        ("student", "How is it going?"),
        ("patient", "Pretty well."),
        ("student", "mean"),
        ("patient", "Sure. I mean like I went to bed earlier, but by morning I was still worn out, like"),
        ("student", "Okay. What what is your story."),
        ("patient", "Two weeks I've been waking up tired, even when I try to sleep more. "
                    "I even lost my place reading to my class once."),
    ])
    review = evaluate(replace(data, complete=False)).review

    assert review["score_percent"] is None
    assert {row["status"] for row in review["objectives"]} == {"cannot_assess"}
    assert review["summary"] == (
        "This recap covers the saved part of the call. "
        "The patient said that for two weeks, they’ve been waking up tired, even when they try to sleep more. "
        "They also mentioned that they even lost their place reading to their class once."
    )
    assert len(review["summary_evidence"]) == 2
    assert {source["turn_id"] for source in review["summary_evidence"]} == {data.turns[-1]["id"]}
    assert data.objectives[0]["public_focus"].rstrip(".") in review["next_step"]
    assert "next" in review["next_step"].lower()

    exam = evaluate(replace(data, complete=False, mode="exam"))
    assert exam.review["next_step"] is None


def test_recap_reports_one_sided_recording(review_provider):
    data = sample(0, [("student", "What helps you plan for a busy week?"),
                      ("patient", "Unheard fictional patient words.")])
    data.turns[1].update(delivery="partial", verified_prefix_chars=0)
    data = replace(data, objectives=data.objectives[:1], complete=False,
                   reviewer_policy_version="communication-v2/gpt-6-luna")
    requests = []

    def provider(request):
        requests.append(json.loads(request.content)["text"]["format"]["name"])
        return provider_response({"results": [{"objective_id": data.objectives[0]["id"],
                                   "status": "cannot_assess", "action": None, "opportunity": None,
                                   "confirmation": None}],
                                  "disclosures": []})

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        result = evaluate(data, client)

    assert requests == ["communication_evidence", "communication_evidence"]
    assert "Only your side" in result.review["summary"]
    assert result.review["summary_evidence"] == []
    assert result.review["next_step"] is None


@pytest.mark.parametrize("attempt", [{"reviewer_policy_version": "communication-v2/gpt-6-luna",
                                     "objective_count": 1}], indirect=True)
@pytest.mark.parametrize("recap_outcome", ["verified", "budget", "timeout", "bad_citation", "unsupported"])
def test_final_review_publishes_verified_synthesis_or_uses_fallback(
        attempt, review_provider, monkeypatch, recap_outcome):
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS", "4")
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS_PER_SUBJECT", "3" if recap_outcome == "budget" else "4")
    data = sample(0, [
        ("student", "How is it going?"),
        ("patient", "Pretty well."),
        ("student", "Walk me through a normal working week."),
        ("patient", "My shifts change from week to week, so I plan day by day."),
        ("patient", "Unheard fictional patient words."),
    ])
    data.turns[4].update(delivery="partial", verified_prefix_chars=0)
    change(attempt, ended=True, turns=data.turns)
    now = utcnow() + timedelta(days=183)
    global_key = f"responses:{now.date()}"
    with transaction() as session:
        owner = session.get(PathAttempt, attempt).owner_sub
    subject_key = f"{global_key}:{sha256(owner.encode()).hexdigest()}"
    requests = []
    synthesis = "You explored the patient’s work routine. They plan day by day because their shifts change weekly."
    if recap_outcome == "unsupported":
        synthesis = "You explored the patient’s work routine. They agreed to change their work schedule."

    def provider(request):
        body = json.loads(request.content)
        wire_format = body["text"]["format"]
        name = wire_format["name"]
        requests.append(name)
        payload = json.loads(body["input"])
        if name in {"call_recap", "call_recap_check"}:
            assert payload["turns"] == data.assessable_turns()
            assert not payload["complete"]
        if name == "call_recap":
            assert set(payload) == {"turns", "complete"}
            if recap_outcome == "timeout":
                raise httpx.ReadTimeout("Fictional recap timeout")
            final_source = data.turns[4 if recap_outcome == "bad_citation" else 3]
            return provider_response({"text": synthesis, "evidence": [citation(data.turns[2]), citation(final_source)]})
        if name == "call_recap_check":
            assert set(payload) == {"turns", "complete", "proposed"}
            assert payload["proposed"]["text"] == synthesis
            return provider_response({"supported": recap_outcome == "verified"})
        assert name == "communication_evidence"
        assert "recap_supported" not in wire_format["schema"]["properties"]
        assert "recap" not in payload.get("proposed", {})
        assert payload["turns"] == data.assessable_turns()
        objective = payload["objectives"][0]
        return provider_response({"results": [{"objective_id": objective["id"], "status": "demonstrated",
                                   "action": citation(data.turns[2]), "opportunity": None,
                                   "confirmation": None}], "disclosures": []})

    try:
        with httpx.Client(transport=httpx.MockTransport(provider)) as client:
            assert queue.run_once(lambda: now, reviewer=lambda prepared: evaluate(prepared, client), kind="review")
        assert requests.count("communication_evidence") == 2
        assert requests.count("call_recap") == (0 if recap_outcome == "budget" else 1)
        assert requests.count("call_recap_check") == (1 if recap_outcome in {"verified", "unsupported"} else 0)
        with transaction() as session:
            persisted = session.get(PathAttempt, attempt)
            assert persisted.review_status == "available" and persisted.review_reason is None
            review = queue.assessment_detail(session, persisted).review
            assert review.score_percent == 100
            assert "How is it going?" not in review.summary and "Unheard fictional patient words." not in review.summary
            assert review.summary.startswith("This recap covers the saved part of the call.")
            assert (synthesis in review.summary) == (recap_outcome == "verified")
            if recap_outcome != "verified":
                assert "their shifts change from week to week" in review.summary
            expected_sources = data.turns[2:4] if recap_outcome == "verified" else data.turns[3:4]
            assert [(str(source.turn_id), source.quote) for source in review.summary_evidence] == [
                (turn["id"], turn["text"]) for turn in expected_sources]
            reserved_requests = 2 if recap_outcome == "budget" else 4
            assert [session.get(PathWorkerState, key).count for key in (global_key, subject_key)] == [reserved_requests] * 2
    finally:
        with transaction() as session:
            session.execute(delete(PathWorkerState).where(PathWorkerState.key.in_((global_key, subject_key))))
