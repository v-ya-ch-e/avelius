from datetime import timedelta
from uuid import UUID, uuid4

from avelius_contracts.examples import example
from fastapi.testclient import TestClient

from app.db import transaction
from app.main import app
from app.models import Review, Turn
from app.retention import maintain
from attempt_helpers import auth, make_attempt, now, owner_records


def test_archive_retains_original_review_and_only_exposes_delivered_words():
    with owner_records() as owner:
        with transaction() as session:
            stamp = now()
            attempt = make_attempt(session, owner=owner, created_at=stamp, phase="ended", outcome="ended_by_student",
                                   started_at=stamp, ended_at=stamp + timedelta(seconds=1), transcript_revision=1,
                                   transcript_status="partial", review_status="available")
            aid, version = attempt.id, attempt.version_id
            session.add(Turn(attempt_id=aid, speaker="patient", text="Hello. Entirely unheard.",
                             start_ms=100, finality="final", delivery="partial", verified_prefix_chars=6))
            session.add(Turn(attempt_id=aid, speaker="patient", text="Never heard", start_ms=200,
                             finality="final", delivery="unverified"))
            review = example("review")
            citation = review["summary_evidence"][0]
            session.add(Turn(id=UUID(citation["turn_id"]), attempt_id=aid, speaker="student",
                             text=citation["quote"], start_ms=200, finality="final", delivery="captured",
                             verified_prefix_chars=len(citation["quote"])))
            session.flush()
            session.add(Review(attempt_id=aid, transcript_revision=1, content=review))
        url = f"/v1/attempts/{aid}"
        with TestClient(app) as client:
            headers = auth(owner)
            detail = client.get(url, headers=headers).raise_for_status().json()
            assert detail["attempt"]["version_id"] == str(version)
            assert detail["review"] == example("review") and "bundle" not in detail["attempt"]
            transcript = client.get(url + "/transcript", params={"revision": 1}, headers=headers).raise_for_status().json()
            assert [turn["text"] for turn in transcript["turns"]] == ["Hello.", citation["quote"]]
            assert client.get("/v1/attempts/latest", headers=headers).json()["attempt"]["id"] == str(aid)
            assert client.get(url, headers=auth("other")).status_code == 404
            assert client.get(url, headers=auth(owner, cases=[str(uuid4())])).status_code == 404
            assert client.get(url + "/transcript", params={"revision": 2}, headers=headers).status_code == 409
            assert client.post(url + "/join", headers=headers).status_code == 404
            assert client.post("/v1/attempts", headers=headers).status_code == 404


def test_archived_attempts_still_expire():
    with owner_records() as owner:
        with transaction() as session:
            aid = make_attempt(session, owner=owner, created_at=now() - timedelta(days=100)).id
        maintain()
        assert TestClient(app).get(f"/v1/attempts/{aid}", headers=auth(owner)).status_code == 404
