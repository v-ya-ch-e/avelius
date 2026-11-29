from datetime import timedelta
from uuid import uuid4

import pytest
from avelius_contracts import v2
from avelius_contracts.examples import example_v2
from sqlalchemy import delete, select

from app import cases_client
from app.course_progress import PathStepCompletion
from app.db import transaction, utcnow
from app.models_v2 import PathAttempt, PathReview, TranscriptSnapshot
from app.retention import maintain
from test_path_attempts import path_call, path_token


@pytest.mark.parametrize(("outcome", "auto_completed", "current_revision", "preserved"), [
    ("ended_by_student", False, 1, True),
    ("ended_by_student", True, 1, True),
    ("ended_by_student", False, 2, False),
    ("interrupted", False, 1, False),
])
def test_expiry_keeps_only_current_qualified_completion(path_call, monkeypatch, outcome, auto_completed,
                                                       current_revision, preserved):
    client, subject, pin = path_call
    clock = utcnow()
    created = clock - timedelta(days=7, minutes=1)
    headers = path_token(subject, paths=[pin.path_id])
    progress_url = f"/v2/paths/{pin.path_id}/progress"
    other_publication = uuid4()
    monkeypatch.setenv("AVELIUS_RETENTION_DAYS", "7")

    def published_path(path_id, publication_id):
        path = example_v2("path")
        path["publication_id"] = publication_id
        for step in path["steps"]:
            step["publication_id"] = publication_id
        return v2.PublicPath.model_validate(path)

    monkeypatch.setattr(cases_client, "published_path", published_path)

    def progress(credential=headers, publication=pin.publication_id):
        return client.get(progress_url, headers=credential, params={"publication_id": str(publication)}
                          ).raise_for_status().json()["steps"]

    def add_expired(session):
        attempt = PathAttempt(owner_sub=subject, start_key=uuid4(), path_id=pin.path_id, step_id=pin.step_id,
                              publication_id=pin.publication_id, draft_revision=pin.draft_revision,
                              pin=pin.model_dump(mode="json"), mode="practice", phase="ended", outcome=outcome,
                              closure="confirmed", live_progress=auto_completed, auto_completed=auto_completed,
                              created_at=created, started_at=created, ended_at=created + timedelta(seconds=30),
                              transcript_revision=current_revision, review_status="available")
        session.add(attempt)
        session.flush()
        review = example_v2("review")
        review["objectives"][0]["status"] = "partly_demonstrated"
        review.update(demonstrated_count=0, score_percent=50, rating="Developing")
        session.add(PathReview(attempt_id=attempt.id, revision=1, content=review))
        session.add(TranscriptSnapshot(attempt_id=attempt.id, revision=current_revision,
                                       turns=example_v2("transcript")["turns"]))
        return attempt.id

    try:
        with transaction() as session:
            # Two qualifying attempts for one step still yield one completion.
            ids = [add_expired(session) for _ in range(2 if preserved else 1)]
        before = progress()
        assert before[0]["started"] == len(ids)
        assert before[0]["completed"] is preserved

        maintain(clock)
        maintain(clock)

        after = progress()
        assert after[0]["started"] == 0 and after[0]["latest_attempt_id"] is None
        assert after[0]["completed"] is preserved and after[1]["can_start"] is preserved
        other = path_token(f"other-{uuid4()}", paths=[pin.path_id])
        assert not progress(other)[0]["completed"]
        assert not progress(publication=other_publication)[0]["completed"]

        next_body = {"path_id": str(pin.path_id), "step_id": after[1]["step_id"],
                     "expected_publication_id": str(pin.publication_id)}
        response = client.post("/v2/attempts", headers=headers | {"Idempotency-Key": str(uuid4())}, json=next_body)
        assert response.status_code == (201 if preserved else 409)
        if not preserved:
            assert response.json()["error"]["code"] == "step_locked"
        with transaction() as session:
            assert all(session.get(PathAttempt, key) is None for key in ids)
            assert all(session.get(PathReview, (key, 1)) is None for key in ids)
            assert all(session.get(TranscriptSnapshot, (key, current_revision)) is None for key in ids)
            completions = session.scalars(select(PathStepCompletion).where(PathStepCompletion.owner_sub == subject)).all()
            assert len(completions) == int(preserved)
    finally:
        with transaction() as session:
            session.execute(delete(PathStepCompletion).where(PathStepCompletion.owner_sub == subject))
