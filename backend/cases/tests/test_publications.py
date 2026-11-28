from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import event, func, select

from avelius_contracts.examples import example
from avelius_contracts.models import Brief, Bundle, Objectives, Publication
from app import publications
from app.db import transaction
from app.models import Case, Published
from case_helpers import headers, new_case


@pytest.fixture
def fixture(monkeypatch):
    client, case_id = new_case(monkeypatch)
    return client, case_id, f"/v1/studio/cases/{case_id}/publications", f"/internal/v1/cases/{case_id}/resolve"


@pytest.fixture
def service():
    return {"Authorization": "Bearer " + os.environ["SERVICE_TOKEN"]}


def save(client, key, edit):
    case = client.get("/v1/studio/case").json()
    edit(case["draft"])
    result = client.put(f"/v1/studio/cases/{key}/draft",
                        json={"base_revision": case["draft_revision"], "draft": case["draft"]})
    assert result.status_code == 200, result.text
    return result.json()["draft_revision"]


def test_publish_replay_and_history(fixture):
    client, key, path, _ = fixture
    assert client.get("/v1/practice", headers=headers(key, "learner")).json() == {"brief": None}
    first = client.post(path, json={"draft_revision": 1})
    assert first.status_code == 201
    one = first.json()
    assert Publication.model_validate(one).version_number == 1
    assert save(client, key, lambda draft: draft.update(active_preset="talkative")) == 2
    assert save(client, key, lambda draft: draft["patient"].update(name="Mara")) == 3
    stale = client.post(path, json={"draft_revision": 2})
    assert stale.status_code == 409 and stale.json()["error"]["current_revision"] == 3
    two = client.post(path, json={"draft_revision": 3}).json()
    assert two["version_number"] == 2
    replay = client.post(path, json={"draft_revision": 1})
    assert replay.status_code == 200 and replay.json() == one
    assert client.get("/v1/studio/case").json()["publication"] == two
    page = client.get(path, params={"limit": 1}).json()
    assert page["items"] == [two]
    assert client.get(path, params={"cursor": page["next_cursor"]}).json() == {"items": [one], "next_cursor": None}
    assert client.get(path, params={"cursor": "broken"}).status_code == 422


def test_concurrent_publish_and_resolve(fixture, service, monkeypatch):
    client, _, path, resolve = fixture
    start = Barrier(2)
    original = publications.load_case
    def simultaneous(*args, **kwargs):
        if kwargs.get("lock"):
            start.wait(8)
        return original(*args, **kwargs)
    monkeypatch.setattr(publications, "load_case", simultaneous)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client.post(path, json={"draft_revision": 1}), range(2)))
    assert sorted(r.status_code for r in results) == [200, 201]
    assert results[0].json() == results[1].json()
    v1 = results[0].json()
    save(client, v1["case_id"], lambda draft: draft.update(active_preset="talkative"))
    with ThreadPoolExecutor(2) as pool:
        publishing = pool.submit(client.post, path, json={"draft_revision": 2})
        reading = pool.submit(client.post, resolve, json={"expected_version_id": v1["version_id"]}, headers=service)
        assert publishing.result().status_code == 201
        response = reading.result()
    if response.status_code == 200:
        assert response.json()["version_id"] == v1["version_id"]
        assert response.json()["selected_preset"]["key"] == "reserved"
    else:
        assert response.status_code == 409 and response.json()["error"]["code"] == "version_changed"


def test_pointer_failure_rolls_back_insert(fixture):
    client, key, path, _ = fixture
    def fail(*_):
        raise RuntimeError("private-test-sentinel")
    event.listen(Case, "before_update", fail)
    try:
        response = client.post(path, json={"draft_revision": 1})
    finally:
        event.remove(Case, "before_update", fail)
    assert response.status_code == 503 and "private-test-sentinel" not in response.text
    with transaction() as session:
        assert session.scalar(select(func.count()).where(Published.case_id == key)) == 0
        assert session.get(Case, key).current_version_id is None
    assert client.post(path, json={"draft_revision": 1}).json()["version_number"] == 1


def test_public_private_projections_and_permanent_pins(fixture, service, monkeypatch):
    client, key, path, resolve = fixture
    def private_edit(draft):
        draft["presets"][0]["style"] = "style-sentinel"
        draft["presets"][0]["reluctance"] = "concern-sentinel"
        draft["facts"][3]["truth"] = "fact-sentinel"
        draft["objectives"][0]["demonstrated"] = "rubric-sentinel"
    revision = save(client, key, private_edit)
    one = client.post(path, json={"draft_revision": revision}).json()
    preview_request = dict(example("resolve_preview"), draft_revision=revision)
    publication_request = dict(example("resolve_published"), expected_version_id=one["version_id"])
    published = Bundle.model_validate(client.post(resolve, json=publication_request, headers=service).json())
    preview = Bundle.model_validate(client.post(resolve, json=preview_request, headers=service).json())
    assert set(published.model_dump()) == set(example("bundle"))
    assert preview.version_id is preview.version_number is None and preview.draft_revision == revision
    assert preview.selected_preset == published.selected_preset
    brief_raw = client.get("/v1/practice", headers=headers(key, "learner"))
    assert "sentinel" not in brief_raw.text
    brief = brief_raw.json()["brief"]
    assert set(brief) == set(example("brief"))
    assert set(brief["patient"]) == set(example("brief")["patient"])
    assert str(Brief.model_validate(brief).version_id) == one["version_id"]
    assert all(isinstance(label, str) for label in brief["focus"])
    focus_url = f"/internal/v1/cases/{key}/publications/{one['version_id']}/objectives"
    focuses = client.get(focus_url, headers=service)
    assert focuses.status_code == 200
    frozen_labels = Objectives.model_validate(focuses.json()).objectives
    assert [o.public_focus for o in frozen_labels] == brief["focus"]
    assert focuses.json()["objectives"][0].keys() == example("objectives")["objectives"][0].keys()

    def later(draft):
        draft["active_preset"] = "talkative"
        draft["objectives"][0]["public_focus"] = "A different invitation"
        draft["rules"][2]["suitable_approaches"] = ["A different question"]
    next_revision = save(client, key, later)
    two = client.post(path, json={"draft_revision": next_revision}).json()
    updated = Bundle.model_validate(client.post(resolve, json={"expected_version_id": two["version_id"]},
                                               headers=service).json())
    for frozen in (preview, published):
        assert frozen.selected_preset.key == "reserved" and updated.selected_preset.key == "talkative"
        assert frozen.selected_preset.voice_key == "mara-en-v1"
        assert frozen.rules[2] != updated.rules[2] and frozen.objectives[0] != updated.objectives[0]
    assert client.get(focus_url, headers=service).json() == focuses.json()
    assert client.post(resolve, json=publication_request, headers=service).status_code == 409
    assert client.post(resolve, json=preview_request, headers=service).status_code == 409
    def fail(*args):
        raise RuntimeError("private-query-sentinel")
    monkeypatch.setattr(publications, "load_draft", fail)
    failed = client.get("/v1/practice", headers=headers(key, "learner"))
    assert failed.status_code == 503 and "sentinel" not in failed.text and "brief" not in failed.json()


def test_private_selector_validation_and_incomplete_draft(fixture, service):
    client, key, path, resolve = fixture
    assert client.post(resolve, json={"draft_revision": 1}).status_code == 401
    for body in ({}, {"expected_version_id": str(uuid4()), "draft_revision": 1}, {"draft_revision": None}):
        assert client.post(resolve, headers=service, json=body).status_code == 422
    first = client.post(path, json={"draft_revision": 1}).json()
    other = uuid4()
    assert client.get(f"/internal/v1/cases/{other}/publications/{first['version_id']}/objectives",
                      headers=service).status_code == 404
    rev = save(client, key, lambda d: d["lesson"].update(task=""))
    for route, auth in [(path, headers(key)), (resolve, service)]:
        result = client.post(route, headers=auth, json={"draft_revision": rev})
        assert result.status_code == 422
        assert result.json()["error"]["fields"][0]["path"] == "/draft/lesson/task"
    assert client.get("/v1/practice", headers=headers(key, "learner")).json()["brief"]["version_id"] == first["version_id"]
