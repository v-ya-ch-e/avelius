import json
from uuid import UUID, uuid4, uuid5

import httpx
import pytest

from avelius_contracts import v2
from avelius_contracts.disclosure_rules import (
    MAX_DISCLOSURE_RULE_BYTES, bounded_disclosure_rules, disclosure_rule_bytes,
)
from app.disclosure_review import (
    DisclosureJudgment, Excerpt, agreed_findings, contaminated, validated_findings,
)
from test_path_attempts import make_call, path_call, path_token


def scene():
    timing = {"id": str(uuid4()), "knowledge": "known", "disclosure": "sensitive",
              "patient_wording": "The appointment is on Monday morning.",
              "approaches": ["Ask which day the appointment is scheduled for."],
              "boundaries": ["The patient waits for a relevant question about scheduling."]}
    turns = [
        {"id": str(uuid4()), "speaker": "student", "text": "How is your day going?"},
        {"id": str(uuid4()), "speaker": "patient", "text": "I'm seeing them first thing next Monday."},
        {"id": str(uuid4()), "speaker": "student", "text": "When are you booked?"},
    ]
    candidate = DisclosureJudgment(fact_id=timing["id"], state="early",
                                    patient=Excerpt(turn_id=turns[1]["id"], quote="first thing next Monday"),
                                    trigger=Excerpt(turn_id=turns[0]["id"], quote="How is your day going?"))
    return timing, turns, candidate


def test_authored_paraphrase_classification_requires_agreement_to_confirm():
    rule, turns, candidate = scene()
    findings = validated_findings([rule], turns, [candidate])
    assert agreed_findings(findings, findings) == [
        {"fact_id": rule["id"], "turn_id": turns[1]["id"], "trigger_turn_id": turns[0]["id"], "state": "early"}]
    direct = [dict(turns[0], text="What day are you seeing them?"), *turns[1:]]
    permitted = candidate.model_copy(update={"state": "permitted", "trigger": Excerpt(
        turn_id=turns[0]["id"], quote=direct[0]["text"])})
    accepted = validated_findings([rule], direct, [permitted])
    assert agreed_findings(accepted, accepted)[0]["state"] == "permitted"
    disputed = agreed_findings(findings, accepted)
    assert disputed[0]["state"] == "uncertain"
    objective = {"fact_ids": [rule["id"]]}
    assert contaminated(disputed, objective, {turns[1]["id"]})
    assert not contaminated(accepted, objective, {turns[1]["id"]})
    assert not contaminated(disputed, {"fact_ids": [str(uuid4())]}, {turns[1]["id"]})


@pytest.mark.parametrize("invalid", ["unplayed", "invented_quote", "learner_as_patient", "late_trigger", "unknown_fact", "duplicate"])
def test_disclosure_validation_rejects_unsupported_patient_and_trigger_evidence(invalid):
    rule, turns, candidate = scene()
    candidates = [candidate]
    if invalid == "unplayed":
        turns.pop(1)
    elif invalid == "invented_quote":
        candidate.patient.quote = "next Tuesday"
    elif invalid == "learner_as_patient":
        candidate.patient = Excerpt(turn_id=turns[0]["id"], quote=turns[0]["text"])
    elif invalid == "late_trigger":
        candidate.trigger = Excerpt(turn_id=turns[2]["id"], quote=turns[2]["text"])
    elif invalid == "unknown_fact":
        candidate.fact_id = str(uuid4())
    else:
        candidates.append(candidate)
    assert validated_findings([rule], turns, candidates) == []


def test_a_protected_fact_without_a_trigger_cannot_be_certified_as_permitted():
    rule, turns, candidate = scene()
    candidate.state, candidate.trigger = "permitted", None
    assert validated_findings([rule], turns, [candidate])[0]["state"] == "observed"
    rule["disclosure"] = "opening"
    assert validated_findings([rule], turns, [candidate])[0]["state"] == "permitted"


def test_retained_disclosure_rules_prefer_referenced_facts_and_bound_utf8_bytes():
    rule, _, _ = scene()
    first, second = (dict(rule, id=str(uuid4()), boundaries=["ö" * (MAX_DISCLOSURE_RULE_BYTES // 3)])
                     for _ in range(2))
    assert disclosure_rule_bytes([first, second]) > MAX_DISCLOSURE_RULE_BYTES
    kept, omitted = bounded_disclosure_rules([first, second], {second["id"]})
    assert kept == [second] and omitted == [first["id"]]
    assert disclosure_rule_bytes(kept) <= MAX_DISCLOSURE_RULE_BYTES


@pytest.mark.parametrize("early", [True, False])
def test_worker_applies_authored_disclosure_rules_and_keeps_findings_private(path_call, monkeypatch, early):
    from app import assessment, assessment_jobs, attempts_v2, cases_client, stream_evidence

    client, _, pin = path_call
    rule, scene_turns, _ = scene()
    actor = pin.actor.model_copy(update={"facts": [v2.ActorFact.model_validate(rule)]})
    objective, independent = pin.assessment.objectives[:2]
    objective = objective.model_copy(update={"fact_ids": [UUID(rule["id"])]})
    independent = independent.model_copy(update={"fact_ids": []})
    rubric = pin.assessment.model_copy(update={"objectives": [objective, independent]})
    updated_pin = pin.model_copy(update={"actor": actor, "assessment": rubric,
                                         "reviewer_policy_version": "communication-v2/test-model"})
    monkeypatch.setattr(cases_client, "resolve_step", lambda *_: updated_pin)
    headers, _, attempt_id = make_call(path_call)
    aid = UUID(attempt_id)
    href = f"/v2/attempts/{attempt_id}"
    admission = client.post(href + "/join", headers=headers).raise_for_status().json()
    issued = attempts_v2.redeem(aid, admission["ticket"])
    provider = f"fictional-{attempt_id}"
    attempts_v2.mark_open(aid, issued.epoch, provider)
    if not early:
        scene_turns[0]["text"] = "What day are you seeing them?"
    keys = ["scheduling-question", "scheduling-answer", "followup-question"]
    proof = {"generation_completed": True, "sent_samples": 240, "played_samples": 240}
    for i, (key, raw) in enumerate(zip(keys, scene_turns, strict=True)):
        delivery = "played" if raw["speaker"] == "patient" else "captured"
        turn = dict(raw, id=str(uuid5(aid, key)), start_ms=i, end_ms=None, finality="final", delivery=delivery,
                    interrupted=False, verified_prefix_chars=len(raw["text"]))
        assert stream_evidence.record(aid, provider, issued.epoch, key, key, 1, turn, proof if i == 1 else None)
    client.post(href + "/end", headers=headers, json={"reason": "ended_by_student"}).raise_for_status()
    attempts_v2.mark_closed(aid, issued.epoch, confirmed=True)
    for setting, value in {"AVELIUS_REVIEW_MODE": "openai", "AVELIUS_REVIEW_MODELS": "test-model",
                           "OPENAI_REVIEW_API_KEY": "fictional", "AVELIUS_OPENAI_PROJECT_VERIFIED": "1",
                           "AVELIUS_REVIEW_DAILY_REQUESTS": "unlimited"}.items():
        monkeypatch.setenv(setting, value)
    requests = []

    def provider_response(request):
        body = json.loads(request.content)
        payload = json.loads(body["input"])
        name = body["text"]["format"]["name"]
        requests.append(name)
        if name == "call_recap":
            assert set(payload) == {"turns", "complete"}
            text = {"type": "output_text", "text": json.dumps({"text": None, "evidence": []})}
            return httpx.Response(200, json={"status": "completed", "output": [{"type": "message", "content": [text]}]})
        assert name == "communication_evidence"
        assert payload["actor_fact_rules"] == [rule]
        assert payload["objectives"][0]["fact_ids"] == [rule["id"]]
        assert "disclosures" in body["text"]["format"]["schema"]["required"]
        trigger, spoken, followup = payload["turns"]
        result = {
            "results": [
                {"objective_id": str(obj.id), "status": "demonstrated", "opportunity": None, "confirmation": None,
                 "action": {"turn_id": action["id"], "speaker": "student", "quote": action["text"]}}
                for obj, action in ((objective, trigger), (independent, followup))],
            "disclosures": [{"fact_id": rule["id"], "state": "early" if early else "permitted",
                             "patient": {"turn_id": spoken["id"], "quote": "first thing next Monday"},
                             "trigger": {"turn_id": trigger["id"], "quote": trigger["text"]}}],
        }
        text = {"type": "output_text", "text": json.dumps(result)}
        return httpx.Response(200, json={"status": "completed", "output": [{"type": "message", "content": [text]}]})

    with httpx.Client(transport=httpx.MockTransport(provider_response)) as http:
        assert assessment_jobs.run_once(reviewer=lambda data: assessment.evaluate(data, http))
    assert sorted(requests) == ["call_recap", "communication_evidence", "communication_evidence"]
    student_detail = client.get(href, headers=headers).raise_for_status().json()
    review = student_detail["review"]
    assert [result["status"] for result in review["objectives"]] == [
        "cannot_assess" if early else "demonstrated", "demonstrated"]
    assert "disclosures" not in review and "actor_fact_rules" not in str(student_detail)
    educator = path_token("educator", role="educator", paths=[pin.path_id])
    studio_href = f"/v2/studio/paths/{pin.path_id}/steps/{pin.step_id}/attempts/{aid}"

    def studio():
        response = client.get(studio_href, params={"publication_id": str(pin.publication_id)}, headers=educator)
        return response.raise_for_status().json()["disclosures"]

    assert studio() == [{"fact_id": rule["id"], "state": "early" if early else "permitted",
                         "turn_id": str(uuid5(aid, keys[1])), "trigger_turn_id": str(uuid5(aid, keys[0]))}]
    assert stream_evidence.correct_student(aid, provider, keys[0], 2, "corrected-question", "Hello.")
    assert studio() == []
    assert client.get(href, headers=headers).raise_for_status().json()["review"] is None
