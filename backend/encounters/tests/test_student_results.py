from datetime import timedelta
from uuid import uuid4

import httpx
from avelius_contracts import v2
from avelius_contracts.access import STUDIO_COOKIE, SafeError
from avelius_contracts.examples import example_v2
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import cases_client
from app.db import transaction, utcnow
from app.main import app
from app.models_v2 import PathAttempt, PathReview
from test_path_attempts import path_token


def test_student_results_uses_publication_and_current_original_reviews(monkeypatch):
    path, other_path, publication, older = (uuid4() for _ in range(4))
    practice, exam = uuid4(), uuid4()
    named, no_attempt, legacy, exam_owner = (f"private-{uuid4()}" for _ in range(4))
    owner_headers = {"Cookie": f"{STUDIO_COOKIE}=owner-session"}
    briefs = v2.PublicPath.model_validate(example_v2("path")).steps
    source = example_v2("bundle")
    stamp = utcnow()

    def published_path(path_id, pub_id):
        if pub_id not in {publication, older}:
            raise SafeError(404, "not_found", "Resource not found.")
        keys = {"practice": practice, "exam": exam}
        steps = [brief.model_copy(update={"path_id": path_id, "publication_id": pub_id, "step_id": keys[brief.mode]})
                 for brief in briefs]
        return v2.PublicPath(path_id=path_id, publication_id=pub_id, title="Fictional class", steps=steps)

    def authority(method, url, body, _):
        assert (method, url, body["role"], body["include_course_roster"]) == (
            "POST", "/internal/v2/auth/resolve", "educator", True)
        request = httpx.Request(method, f"https://cases.example{url}")
        if body["credential"] != "owner-session":
            return httpx.Response(404, request=request,
                                  json={"error": {"code": "not_found", "message": "Missing", "fields": []}})
        return httpx.Response(200, json={"subject": "fictional-professor", "role": "educator", "account_id": str(uuid4()),
                                         "course_roster": [{"subject": named, "display_name": "Fictional Learner"},
                                                           {"subject": no_attempt, "display_name": "Joined Recently"}]},
                              request=request)

    def attempt(session, subject, order, *, course=path, pub=publication, step=practice,
                mode="practice", outcome="ended_by_student", score=None, **fields):
        at = stamp + timedelta(seconds=order)
        binding = dict(path_id=course, publication_id=pub, step_id=step)
        pin = source | {key: str(value) if value else None for key, value in binding.items()}
        pin["brief"] = source["brief"] | {"mode": "exam" if mode == "exam" else "practice"}
        row = PathAttempt(owner_sub=subject, start_key=uuid4(), **binding, draft_revision=1, mode=mode, pin=pin,
                          phase="ended" if outcome else "active", outcome=outcome, created_at=at, started_at=at,
                          ended_at=at if outcome else None, transcript_revision=1,
                          review_status="available" if score is not None else "not_started", **fields)
        session.add(row)
        session.flush()
        if score is not None:
            session.add(PathReview(attempt_id=row.id, revision=1, content=example_v2("review") | {"score_percent": score}))
        return row.id

    monkeypatch.setenv("AVELIUS_ACCOUNTS_ENABLED", "1")
    monkeypatch.setattr(cases_client, "published_path", published_path)
    monkeypatch.setattr(cases_client, "_request", authority)
    try:
        with transaction() as session:
            first = attempt(session, named, 0, score=84, live_progress=True, auto_completed=True)
            newest = attempt(session, named, 3, outcome=None)
            legacy_attempt = attempt(session, legacy, 1, score=36)
            incomplete_exam = attempt(session, exam_owner, 2, step=exam, mode="exam", outcome="interrupted", score=100)
            attempt(session, "preview-subject", 5, pub=None, mode="preview", score=100)
            attempt(session, "replay-subject", 6, mode="replay", score=100, parent_attempt_id=first,
                    parent_revision=1, moment_id=uuid4(), checkpoint_turn_id=uuid4())
            attempt(session, named, 7, pub=older, score=99)
            cross_course = attempt(session, legacy, 1, course=other_path, score=36)

        with TestClient(app) as client:
            url = f"/v2/studio/paths/{path}/results"
            query = {"publication_id": str(publication)}

            def read(*, endpoint=url, **params):
                answer = client.get(endpoint, params=query | params, headers=owner_headers)
                return v2.StudentResults.model_validate(answer.raise_for_status().json())

            assert client.get(url, params=query).status_code == 401
            assert client.get(url, params=query, headers={"Cookie": f"{STUDIO_COOKIE}=another-educator"}).status_code == 404
            assert client.get(url, params=query, headers=path_token("learner", paths=[path])).status_code == 403
            all_results = read()
            assert {step.step_id for step in all_results.steps} == {practice, exam}
            assert all_results.summary.model_dump() == {"student_count": 4, "active_student_count": 3,
                                                       "scored_attempt_count": 2, "average_score_percent": 60}
            assert [row.display_name for row in all_results.items] == ["Fictional Learner", None, None, "Joined Recently"]
            named_row, exam_row, legacy_row, inactive_row = all_results.items
            assert (named_row.attempt_count, named_row.passed_step_count, named_row.latest_attempt.id) == (2, 1, newest)
            assert exam_row.latest_attempt.id == incomplete_exam and exam_row.latest_attempt.review_status == "unavailable"
            assert exam_row.latest_attempt.score_percent is None
            assert legacy_row.latest_attempt.id == legacy_attempt and legacy_row.latest_attempt.score_percent == 36
            assert legacy_row.latest_attempt.passed is False
            assert inactive_row.attempt_count == 0 and inactive_row.latest_attempt is None
            assert not any(subject in all_results.model_dump_json() for subject in (named, no_attempt, legacy, exam_owner))

            page = read(limit=2)
            second = read(limit=2, cursor=page.next_cursor)
            assert second.next_cursor is None and page.items + second.items == all_results.items
            assert second.summary == page.summary == all_results.summary
            assert client.get(url, params=query | {"cursor": page.next_cursor, "step_id": str(exam)},
                              headers=owner_headers).status_code == 422
            assert client.get(url, params=query | {"step_id": str(uuid4())}, headers=owner_headers).status_code == 404
            by_exam = read(step_id=str(exam))
            assert by_exam.items[0].student_id == exam_row.student_id and by_exam.items[0].latest_attempt.id == incomplete_exam
            assert by_exam.summary.student_count == 4 and by_exam.summary.active_student_count == 1
            assert by_exam.summary.average_score_percent is None and by_exam.summary.scored_attempt_count == 0
            head = read(step_id=str(exam), limit=2)
            tail = read(step_id=str(exam), limit=2, cursor=head.next_cursor)
            assert tail.next_cursor is None and head.items + tail.items == by_exam.items
            assert read(publication_id=str(older)).summary.average_score_percent == 99
            other = read(endpoint=f"/v2/studio/paths/{other_path}/results").items[0]
            assert other.latest_attempt.id == cross_course and other.student_id != legacy_row.student_id

            with transaction() as session:
                corrected = session.get(PathAttempt, first)
                corrected.transcript_revision = 2
                corrected.review_status = "preparing"
            corrected = read(step_id=str(practice))
            assert corrected.summary.average_score_percent == 36 and corrected.summary.scored_attempt_count == 1
            assert corrected.items[0].passed_step_count == 0
    finally:
        with transaction() as session:
            session.execute(delete(PathAttempt).where(PathAttempt.path_id.in_((path, other_path))))
