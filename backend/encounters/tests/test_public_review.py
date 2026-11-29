from uuid import uuid4

import pytest

from avelius_contracts.examples import example_v2

from app import attempts_v2
from app.db import transaction
from app.models_v2 import PathAttempt, PathReview, TranscriptSnapshot
from test_path_attempts import make_call, path_call, path_token


@pytest.mark.parametrize("provenance", ["legacy", "verified", "lost_evidence"])
def test_review_recap_uses_present_verified_evidence(path_call, provenance):
    client, _, pin = path_call
    headers, _, attempt_id = make_call(path_call)
    url = f"/v2/attempts/{attempt_id}"
    ticket = client.post(url + "/join", headers=headers).raise_for_status().json()["ticket"]
    binding = attempts_v2.redeem(attempt_id, ticket)
    attempts_v2.mark_open(attempt_id, binding.epoch, f"fixture-{attempt_id}")
    client.post(url + "/end", headers=headers, json={"reason": "ended_by_student"}).raise_for_status()
    attempts_v2.mark_closed(attempt_id, binding.epoch, confirmed=True)

    def turn(start, speaker, text, delivery):
        return {"id": str(uuid4()), "speaker": speaker, "text": text, "start_ms": start, "end_ms": start + 60,
                "delivery": delivery, "finality": "final", "interrupted": delivery == "partial",
                "verified_prefix_chars": 0 if delivery == "partial" else len(text)}

    turns = [turn(0, "student", "How have your shifts been?", "captured"),
             turn(200, "patient", "My shifts change every week.", "played"),
             turn(400, "patient", "Unplayed fictional line.", "partial")]
    stored = example_v2("review")
    narrative = "You asked about the patient's work shifts. The patient said they change each week."
    stored["summary"] = narrative if provenance == "verified" else "A private fictional detail that was never spoken."
    stored["summary_evidence"] = [{"turn_id": t["id"], "quote": t["text"]} for t in turns[:2]]
    if provenance == "lost_evidence":
        stored["summary_evidence"][1] = {"turn_id": turns[2]["id"], "quote": turns[2]["text"]}
    revision = stored["transcript_revision"]
    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        attempt.transcript_revision, attempt.review_status, attempt.transcript_status = revision, "available", "partial"
        session.add(TranscriptSnapshot(attempt_id=attempt.id, revision=revision, turns=turns))
        session.add(PathReview(attempt_id=attempt.id, revision=revision, content=stored,
                               recap_verified=provenance != "legacy"))

    educator_url = f"/v2/studio/paths/{pin.path_id}/steps/{pin.step_id}/attempts/{attempt_id}"
    student = client.get(url, headers=headers).raise_for_status().json()["review"]
    educator = client.get(educator_url, headers=path_token("teacher", "educator", [pin.path_id]),
                          params={"publication_id": str(pin.publication_id)}).raise_for_status().json()["review"]
    assert student == educator
    if provenance == "verified":
        assert student["summary"] == narrative
        sources = turns[:2]
    else:
        assert student["summary"] == (
            "This recap covers the saved part of the call. "
            "The patient said that their shifts change every week.")
        sources = turns[1:2]
    assert student["summary_evidence"] == [{"turn_id": t["id"], "quote": t["text"]} for t in sources]
