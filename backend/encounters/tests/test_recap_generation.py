import json
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256

import httpx
import pytest
from sqlalchemy import delete

from avelius_contracts.examples import example_v2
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


@pytest.mark.parametrize("outcome", ["approved", "unheard_citation", "fabricated_quote", "rejected", "timeout"])
def test_recap_uses_transcript_only_and_needs_independent_support(review_provider, outcome):
    data = sample(0, [
        ("student", "How is it going?"),
        ("patient", "Pretty well."),
        ("student", "Can you walk me through how work changes your mornings?"),
        ("patient", "My evening shifts make it hard to keep a routine."),
        ("student", "Would it help to talk about what changes on your days off?"),
        ("patient", "On my days off I have a predictable morning."),
        ("patient", "Unheard fictional patient words."),
    ])
    data.turns[-1].update(delivery="partial", verified_prefix_chars=0)
    private_context = "Fictional clinician-only detail."
    data = replace(data, objectives=data.objectives[:1], complete=False, recap_allowed=True,
                   reviewer_policy_version="communication-v2/gpt-6-luna", case_context=(private_context,),
                   actor_facts=tuple(example_v2("bundle")["actor"]["facts"]))
    recap_text = ("You explored how work and days off affect the patient's morning routine. "
                  "The patient said evening shifts disrupt the routine and days off are more predictable.")
    excerpts = [citation(turn) for turn in data.turns[2:6]]
    if outcome == "unheard_citation":
        excerpts[-1] = citation(data.turns[-1])
    elif outcome == "fabricated_quote":
        excerpts[-1]["quote"] = "An invented statement from a real turn."
    proposal = {"text": recap_text, "evidence": excerpts}
    calls = []

    def provider(request):
        body = json.loads(request.content)
        response_format = body["text"]["format"]
        payload = json.loads(body["input"])
        calls.append((response_format["name"], payload))
        assert body["model"] == "gpt-6-luna" and body["store"] is False and response_format["strict"]
        if response_format["name"] == "call_recap":
            assert set(payload) == {"turns", "complete"}
            assert not payload["complete"] and payload["turns"] == data.assessable_turns()
            assert private_context not in body["input"]
            assert "Unheard fictional patient words." not in body["input"]
            if outcome == "timeout":
                raise httpx.ReadTimeout("Fictional recap timeout")
            return provider_response(proposal)

        assert response_format["name"] == "communication_evidence"
        assert payload["case_context"] == [private_context] and payload["actor_fact_rules"]
        judgment = {"objective_id": data.objectives[0]["id"], "status": "demonstrated",
                    "action": citation(data.turns[2]), "opportunity": None, "confirmation": None}
        if outcome == "approved":
            judgment.update(status="cannot_assess", action=None)
        verdict = {"results": [judgment], "disclosures": []}
        if payload.get("proposed", {}).get("recap"):
            assert payload["proposed"]["recap"] == proposal
            verdict["recap_supported"] = outcome == "approved"
        return provider_response(verdict)

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        result = evaluate(data, client)

    assert [name for name, _ in calls].count("call_recap") == 1
    assessments = [payload for name, payload in calls if name == "communication_evidence"]
    assert len(assessments) == 2 and "proposed" not in assessments[0]
    offered = outcome in {"approved", "rejected"}
    assert bool(assessments[1]["proposed"].get("recap")) == offered
    assert result.review["score_percent"] == (None if outcome == "approved" else 100)
    assert result.recap_verified is (outcome == "approved")
    assert (recap_text in result.review["summary"]) is (outcome == "approved")
    assert "Unheard fictional patient words." not in result.review["summary"]
    assert private_context not in result.review["summary"]
    citations = result.review["summary_evidence"]
    assert citations
    assert all(any(source["turn_id"] == turn["id"] and source["quote"] in turn["text"]
                   for turn in data.turns[2:6]) for source in citations)


def test_partial_practice_recaps_substance_and_suggests_public_goal(monkeypatch):
    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "fixture")
    data = sample(0, [
        ("student", "How is it going?"),
        ("patient", "Pretty well."),
        ("student", "Does the tiredness change over the course of the day?"),
        ("patient", "I wake up tired and feel better after lunch."),
        ("student", "How long have you noticed this difficulty at work?"),
        ("patient", "It started about a month ago and makes it harder to concentrate."),
    ])
    result = evaluate(replace(data, complete=False))
    review = result.review

    assert not result.recap_verified
    assert review["score_percent"] is None
    assert {row["status"] for row in review["objectives"]} == {"cannot_assess"}
    assert "How is it going?" not in review["summary"] and "Pretty well." not in review["summary"]
    assert "a month ago" in review["summary"]
    assert len(review["summary_evidence"]) >= 2
    assert data.objectives[0]["public_focus"].rstrip(".") in review["next_step"]
    assert "next" in review["next_step"].lower()

    exam = evaluate(replace(data, complete=False, mode="exam"))
    assert exam.review["next_step"] is None


def test_recap_request_is_skipped_for_one_sided_recording(review_provider):
    data = sample(0, [("student", "What helps you plan for a busy week?"),
                      ("patient", "Unheard fictional patient words.")])
    data.turns[1].update(delivery="partial", verified_prefix_chars=0)
    data = replace(data, objectives=data.objectives[:1], complete=False, recap_allowed=True,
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
@pytest.mark.parametrize(("global_limit", "subject_limit", "expected_requests"), [(2, 3, 2), (3, 2, 2), (3, 3, 3)])
def test_optional_recap_fits_both_review_quotas(attempt, review_provider, monkeypatch, global_limit,
                                              subject_limit, expected_requests):
    monkeypatch.setenv("AVELIUS_REVIEW_MODE", "openai")
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS", str(global_limit))
    monkeypatch.setenv("AVELIUS_REVIEW_DAILY_REQUESTS_PER_SUBJECT", str(subject_limit))
    data = sample(0, [("student", "Walk me through a normal working week."),
                      ("patient", "My shifts change from week to week, so I plan day by day.")])
    change(attempt, ended=True, turns=data.turns)
    now = utcnow() + timedelta(days=183)
    global_key = f"responses:{now.date()}"
    with transaction() as session:
        owner = session.get(PathAttempt, attempt).owner_sub
    subject_key = f"{global_key}:{sha256(owner.encode()).hexdigest()}"
    requests = []

    def provider(request):
        body = json.loads(request.content)
        name = body["text"]["format"]["name"]
        requests.append(name)
        if name == "call_recap":
            return provider_response({"text": None, "evidence": []})
        objective = json.loads(body["input"])["objectives"][0]
        return provider_response({"results": [{"objective_id": objective["id"], "status": "demonstrated",
                                   "action": citation(data.turns[0]), "opportunity": None,
                                   "confirmation": None}], "disclosures": []})

    try:
        with httpx.Client(transport=httpx.MockTransport(provider)) as client:
            assert queue.run_once(lambda: now, reviewer=lambda prepared: evaluate(prepared, client), kind="review")
        assert requests.count("communication_evidence") == 2
        assert requests.count("call_recap") == expected_requests - 2
        with transaction() as session:
            persisted = session.get(PathAttempt, attempt)
            assert persisted.review_status == "available" and persisted.review_reason is None
            assert queue.current_review(session, persisted).score_percent == 100
            assert [session.get(PathWorkerState, key).count for key in (global_key, subject_key)] == [expected_requests] * 2
    finally:
        with transaction() as session:
            session.execute(delete(PathWorkerState).where(PathWorkerState.key.in_((global_key, subject_key))))
