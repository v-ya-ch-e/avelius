from datetime import timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from avelius_contracts.access import Claims, install, user_auth
from avelius_contracts.examples import example
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import cases_client, jobs, review, studio
from app.db import transaction
from app.models import Attempt, Turn
from attempt_helpers import make_attempt, now, owner_records
from review_samples import CLOSED, OPEN


@pytest.fixture
def cohort(monkeypatch):
    case, version = uuid4(), uuid4()
    second_version = uuid4()
    case_calls = []

    def serve(method, url, **kwargs):
        case_calls.append(url)
        assert method == "GET" and "Authorization" in kwargs["headers"]
        request = httpx.Request(method, url)
        allowed = {f"/internal/v1/cases/{case}/publications/{v}/objectives" for v in (version, second_version)}
        if request.url.path in allowed:
            return httpx.Response(200, request=request, json=example("objectives"))
        return httpx.Response(404, request=request, json={"error": {"code": "not_found"}})

    monkeypatch.setattr(cases_client.httpx, "request", serve)
    with owner_records() as owner:
        app = FastAPI()
        install(app)
        app.include_router(studio.router)
        app.dependency_overrides[user_auth] = lambda: Claims(sub="educator", role="educator", case_ids=(case,))
        yield SimpleNamespace(case=case, version=version, other_version=second_version, owner=owner,
                              client=TestClient(app), app=app, calls=case_calls)


def add(cohort, *, version=None, preview=False, ended_as=None, review_status="preparing", words=None,
        transcript_status="complete", created_at=None):
    stamp = created_at or now()
    version = version or cohort.version
    bundle = example("preview_bundle" if preview else "bundle")
    bundle["case_id"] = str(cohort.case)
    if not preview:
        bundle["version_id"] = str(version)
    values = dict(created_at=stamp, case_id=cohort.case, version_id=None if preview else version, bundle=bundle)
    if ended_as:
        values.update(phase="ended", ended_at=stamp+timedelta(seconds=4), outcome=ended_as,
                      started_at=stamp if ended_as != "failed_to_start" else None,
                      review_status=review_status, transcript_status=transcript_status, transcript_revision=1)
    with transaction() as session:
        attempt = make_attempt(session, cohort.owner, preview=preview, **values)
        if words:
            session.add(Turn(attempt_id=attempt.id, speaker="student", start_ms=5, text=words,
                             finality="final", delivery="captured", verified_prefix_chars=len(words)))
            jobs.enqueue(session, attempt.id, "review", 1, stamp)
        return attempt.id


def get(cohort, route, **params):
    params.setdefault("version_id", str(cohort.version))
    return cohort.client.get(f"/v1/studio/cases/{cohort.case}/{route}", params=params)


def counts(cohort):
    response = get(cohort, "stats")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["attempt_count"] == sum(data[k] for k in ("in_progress", "ended_by_student",
                                                          "interrupted", "failed_to_start"))
    for o in data["objectives"]:
        assert o["demonstrated"] <= o["assessable"]
        assert o["assessable"] + o["cannot_assess"] + o["awaiting_or_failed_review"] == (
            data["attempt_count"] - data["in_progress"])
    return data


def test_catalogue_labels_and_zero_state_before_first_attempt(cohort):
    data = counts(cohort)
    objective = example("objectives")["objectives"][0]
    assert data["attempt_count"] == 0 and data["objectives"] == [
        {"objective_id": objective["id"], "label": objective["public_focus"], "demonstrated": 0,
         "assessable": 0, "cannot_assess": 0, "awaiting_or_failed_review": 0}]
    assert get(cohort, "attempts").json() == {"items": [], "next_cursor": None}


def test_version_counts_track_only_current_review_through_correction(cohort):
    aid = add(cohort, ended_as="ended_by_student", words=OPEN)
    add(cohort, ended_as="interrupted", words=CLOSED)
    add(cohort, ended_as="failed_to_start", review_status="unavailable", transcript_status="unavailable")
    add(cohort, ended_as="interrupted", preview=True)
    add(cohort, version=cohort.other_version)
    add(cohort)
    pending = counts(cohort)
    assert pending["in_progress"] == 1 and pending["objectives"][0]["awaiting_or_failed_review"] == 2
    for _ in range(2):
        assert jobs.run_once({"review": review.review_handler})
    settled = counts(cohort)
    assert [settled[k] for k in ("attempt_count", "ended_by_student", "interrupted", "failed_to_start")] == [4,1,1,1]
    objective = settled["objectives"][0]
    assert [objective[k] for k in ("demonstrated", "assessable", "cannot_assess")] == [1,2,1]
    with transaction() as session:
        attempt = session.get(Attempt, aid, with_for_update=True)
        turn = session.query(Turn).filter_by(attempt_id=aid).one()
        turn.text, turn.verified_prefix_chars = "Hello", 5
        attempt.transcript_revision = 2
        attempt.review_status = "failed"
    stale = counts(cohort)["objectives"][0]
    assert [stale[k] for k in ("demonstrated", "assessable", "cannot_assess", "awaiting_or_failed_review")] == [0,1,1,1]
    with transaction() as session:
        attempt = session.get(Attempt, aid, with_for_update=True)
        attempt.review_status = "preparing"
        jobs.enqueue(session, aid, "review", 2, now())
    assert jobs.run_once({"review": review.review_handler})
    updated = counts(cohort)["objectives"][0]
    assert [updated[k] for k in ("demonstrated", "assessable", "cannot_assess", "awaiting_or_failed_review")] == [0,1,2,0]


def test_timestamp_ties_cursor_isolation_and_limits(cohort):
    stamp = now()
    ids = sorted([add(cohort, created_at=stamp) for _ in range(3)], reverse=True)
    add(cohort, version=cohort.other_version, created_at=stamp)
    add(cohort, preview=True, created_at=stamp)
    first = get(cohort, "attempts", limit=2).json()
    assert [a["id"] for a in first["items"]] == [str(a) for a in ids[:2]]
    rest = get(cohort, "attempts", cursor=first["next_cursor"], limit=2).json()
    assert [a["id"] for a in rest["items"]] == [str(ids[2])] and rest["next_cursor"] is None
    assert get(cohort, "attempts", cursor=first["next_cursor"], version_id=str(cohort.other_version)).status_code == 422
    for invalid in ({"limit": 0}, {"limit": 101}, {"cursor": ""}, {"cursor": "malformed"}):
        assert get(cohort, "attempts", **invalid).status_code == 422


@pytest.mark.parametrize("route", ["stats", "attempts"])
def test_missing_or_inaccessible_publication_and_service_failure(cohort, monkeypatch, route):
    assert get(cohort, route, version_id=str(uuid4())).status_code == 404
    n = len(cohort.calls)
    assert cohort.client.get(f"/v1/studio/cases/{uuid4()}/{route}", params={"version_id": str(cohort.version)}).status_code == 404
    assert len(cohort.calls) == n

    def unavailable(*args, **kwargs):
        raise httpx.ConnectError("private outage details")

    monkeypatch.setattr(cases_client.httpx, "request", unavailable)
    response = get(cohort, route)
    assert response.status_code == 503
    assert "private outage" not in response.text
    cohort.app.dependency_overrides[user_auth] = lambda: Claims(sub="other", role="learner", case_ids=(cohort.case,))
    assert get(cohort, route).status_code == 403
