from datetime import timedelta
from uuid import uuid4

from avelius_contracts import v2
from avelius_contracts.examples import example_v2
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app import cases_client
from app.db import transaction
from app.main import app
from app.models_v2 import PathAttempt, PathReview
from attempt_helpers import now
from test_path_attempts import path_token


def test_publication_scoped_progress_studio_and_current_revision(monkeypatch):
    pin = example_v2("bundle")
    path, pub, step = uuid4(), uuid4(), uuid4()
    another_pub = uuid4()
    sub, other = f"learner-{uuid4()}", f"learner-{uuid4()}"
    learner = path_token(sub, paths=[path])
    educator = path_token("teacher", "educator", [path])
    pin.update(path_id=str(path), publication_id=str(pub), step_id=str(step))
    pin["brief"].update(path_id=str(path), publication_id=str(pub), step_id=str(step))
    rubric = v2.Assessment.model_validate(pin["assessment"])
    def resolve_path(path_id, publication_id):
        steps = [dict(pin["brief"], publication_id=str(publication_id))]
        return v2.PublicPath(path_id=path_id, publication_id=publication_id, title="Fictional path", steps=steps)
    monkeypatch.setattr(cases_client, "published_path", resolve_path)
    monkeypatch.setattr(cases_client, "step_assessment", lambda *args: rubric)
    stamp = now()
    def make(session, *, owner=sub, mode="practice", publication=pub, outcome=None, started=True, **kwargs):
        snapshot = dict(pin, publication_id=str(publication) if publication else None,
                        brief=dict(pin["brief"], publication_id=str(publication) if publication else None))
        obj = PathAttempt(owner_sub=owner, start_key=uuid4(), path_id=path, step_id=step,
                          publication_id=publication, draft_revision=1, mode=mode, pin=snapshot,
                          created_at=stamp, started_at=stamp if started else None,
                          ended_at=stamp+timedelta(seconds=1) if outcome else None,
                          phase="ended" if outcome else "active" if started else "joining",
                          outcome=outcome, **kwargs)
        session.add(obj)
        session.flush()
        return obj.id

    try:
        with transaction() as session:
            parent = make(session, outcome="ended_by_student", live_progress=True, auto_completed=True,
                          review_status="available", transcript_revision=1)
            make(session, owner=other, outcome="interrupted", review_status="preparing", transcript_revision=2)
            active = make(session)
            failure = make(session, outcome="failed_to_start", started=False, transcript_status="unavailable")
            make(session, mode="preview", publication=None)
            make(session, mode="replay", parent_attempt_id=parent, moment_id=uuid4(), parent_revision=1, checkpoint_turn_id=uuid4())
            review = example_v2("review")
            session.add(PathReview(attempt_id=parent, revision=1, content=review))

        url = f"/v2/studio/paths/{path}/steps/{step}"
        with TestClient(app) as client:
            def stats(publication=pub):
                res = client.get(url+"/stats", params={"publication_id": str(publication)}, headers=educator)
                assert res.status_code == 200, res.text
                return res.json()
            cohort = stats()
            assert (cohort["attempt_count"], cohort["in_progress"], cohort["failed_to_start"], cohort["interrupted"]) == (4,1,1,1)
            assert cohort["objectives_completed"] == 1 and cohort["ended_by_student"] == 0
            first = cohort["objectives"][0]
            assert (first["assessable"],first["demonstrated"],first["cannot_assess"],first["awaiting_or_failed_review"]) == (1,1,1,2)
            empty = stats(another_pub)
            assert empty["attempt_count"] == 0 and len(empty["objectives"]) == len(rubric.objectives)

            progress_url = f"/v2/paths/{path}/progress"
            activity = client.get(progress_url, params={"publication_id":str(pub)}, headers=learner).json()["steps"][0]
            assert (activity["started"], activity["ended"], activity["failed_to_start"], activity["interrupted"]) == (2,1,1,0)
            assert activity["completed"] and activity["can_start"]
            assert activity["latest_attempt_id"] != str(failure)
            assert activity["in_progress_attempt_id"] == str(active) and activity["latest_finished_attempt_id"] == str(parent)
            assert client.get(progress_url, params={"publication_id":str(another_pub)}, headers=learner).json()["steps"][0]["started"] == 0
            assert client.get(url+"/stats", params={"publication_id":str(pub)}, headers=learner).status_code == 403
            assert client.get(url+"/stats", params={"publication_id":str(pub)}, headers=path_token("outsider","educator")).status_code == 404

            page_params = {"publication_id":str(pub), "limit":2}
            p1 = client.get(url+"/attempts", params=page_params, headers=educator).json()
            p2 = client.get(url+"/attempts", params=page_params | {"cursor":p1["next_cursor"]}, headers=educator).json()
            assert p2["next_cursor"] is None
            assert len({r["id"] for r in p1["items"]+p2["items"]}) == 4
            bad = page_params | {"publication_id":str(another_pub), "cursor":p1["next_cursor"]}
            assert client.get(url+"/attempts", params=bad, headers=educator).status_code == 422
            read_url = url+f"/attempts/{parent}"
            response = client.get(read_url, params=page_params, headers=educator)
            assert response.status_code == 200, response.text
            detail = v2.StudioDetail.model_validate(response.json())
            assert detail.pin.case_id == v2.Bundle.model_validate(pin).case_id
            assert detail.review.transcript_revision == detail.attempt.transcript_revision == 1
            assert detail.passed is True
            assert client.get(read_url, params=page_params, headers=learner).status_code == 403
            assert "pin" not in client.get(f"/v2/attempts/{parent}", headers=learner).json()
            with transaction() as session:
                current = session.get(PathAttempt, parent, with_for_update=True)
                current.transcript_revision, current.review_status = 2, "preparing"
            assert client.get(read_url, params=page_params, headers=educator).json()["review"] is None
            updated = client.get(progress_url, params=page_params, headers=learner).json()["steps"][0]
            assert not updated["completed"] and updated["can_start"]
            assert stats()["objectives"][0]["demonstrated"] == 0
            assert stats()["attempt_count"] == 4
    finally:
        with transaction() as session:
            session.execute(delete(PathAttempt).where(PathAttempt.path_id == path))
