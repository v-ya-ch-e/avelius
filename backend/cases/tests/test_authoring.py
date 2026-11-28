from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
from uuid import uuid4

import pytest

from app import authoring
from app.case_validation import playable_checks
from app.seed import mara_draft
from case_helpers import headers, new_case


def test_save_contention_and_lost_response(monkeypatch):
    client, key = new_case(monkeypatch)
    before = client.get("/v1/studio/case").json()
    assert before["draft_revision"] == 1 and before["checks"] == [] and before["publication"] is None
    edits = []
    for title in ("Morning routine", "Evening routine"):
        draft = deepcopy(before["draft"])
        draft["lesson"]["title"] = title
        edits.append({"base_revision": 1, "draft": draft})
    barrier = Barrier(2)
    actual_load = authoring.load_case
    def simultaneous(*args, **kwargs):
        if kwargs.get("lock"):
            barrier.wait(5)
        return actual_load(*args, **kwargs)
    monkeypatch.setattr(authoring, "load_case", simultaneous)
    path = f"/v1/studio/cases/{key}/draft"
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda payload: client.put(path, json=payload), edits))
    assert sorted(r.status_code for r in responses) == [200, 409]
    loser = next(i for i, r in enumerate(responses) if r.status_code == 409)
    assert responses[loser].json()["error"] == {
        "code": "stale_draft", "message": "Reload the saved draft.", "fields": [], "current_revision": 2}
    # Either editor may lose its reply. Reload and compare its preserved local document.
    current = client.get("/v1/studio/case").json()
    assert current["draft"] == edits[1-loser]["draft"]
    assert current["draft"] != edits[loser]["draft"] and edits[loser]["base_revision"] == 1
    assert current["draft_revision"] == 2


def test_reference_errors_collected_and_head_unchanged(monkeypatch):
    client, key = new_case(monkeypatch)
    draft = client.get("/v1/studio/case").json()["draft"]
    bogus = str(uuid4())
    draft["presets"][0]["opening_fact_ids"] = [bogus]
    draft["presets"][0]["private_concern_fact_id"] = bogus
    draft["rules"][0]["fact_id"] = bogus
    draft["rules"][0]["objective_id"] = bogus
    draft["objectives"][0]["fact_ids"] = [bogus]
    draft["facts"][0]["id"] = draft["facts"][1]["id"]
    response = client.put(f"/v1/studio/cases/{key}/draft", json={"base_revision": 1, "draft": draft})
    assert response.status_code == 422
    assert {f["path"] for f in response.json()["error"]["fields"]} >= {
        "/draft/presets/0/opening_fact_ids/0", "/draft/presets/0/private_concern_fact_id",
        "/draft/rules/0/fact_id", "/draft/rules/0/objective_id", "/draft/objectives/0/fact_ids/0",
        "/draft/facts/1/id"}
    assert client.get("/v1/studio/case").json()["draft_revision"] == 1


def test_incomplete_save_and_repair_preserves_both_presets(monkeypatch):
    client, key = new_case(monkeypatch)
    draft = client.get("/v1/studio/case").json()["draft"]
    saved = deepcopy(draft)
    draft["lesson"]["task"] = ""
    draft["lesson"]["estimated_minutes"] = 0
    draft["presets"][1]["voice_key"] = "unknown"
    draft["active_preset"] = "talkative"
    path = f"/v1/studio/cases/{key}/draft"
    result = client.put(path, json={"base_revision": 1, "draft": draft})
    assert result.status_code == 200
    assert {e["path"] for e in result.json()["checks"]} == {
        "/draft/lesson/task", "/draft/lesson/estimated_minutes", "/draft/presets/1/voice_key"}
    assert result.json()["draft"]["presets"][0] == saved["presets"][0]
    saved["active_preset"] = "talkative"
    result = client.put(path, json={"base_revision": 2, "draft": saved})
    assert result.status_code == 200
    assert result.json()["checks"] == [] and result.json()["draft"]["presets"] == saved["presets"]


@pytest.mark.parametrize("change,location", [
    (("lesson", "estimated_minutes", "4"), "/draft/lesson/estimated_minutes"),
    (("lesson", "title", "a" * 4001), "/draft/lesson/title"),
    (("patient", "age_years", 150), "/draft/patient/age_years"),
    (("patient", "hidden", True), "/draft/patient/hidden"),
])
def test_invalid_types_and_lengths(monkeypatch, change, location):
    client, key = new_case(monkeypatch)
    draft = client.get("/v1/studio/case").json()["draft"]
    group, field, value = change
    draft[group][field] = value
    r = client.put(f"/v1/studio/cases/{key}/draft", json={"base_revision": 1, "draft": draft})
    assert r.status_code == 422 and location in [f["path"] for f in r.json()["error"]["fields"]]
    assert client.get("/v1/studio/case").json()["draft_revision"] == 1


def test_knowledge_permission_and_objective_checks():
    draft = mara_draft()
    # Stage is an organizational label; moving a rule across tabs keeps its permission.
    draft.rules[0].stage = "context"
    assert playable_checks(draft) == []
    sensitive = draft.rules[2]
    draft.presets[0].opening_fact_ids.append(sensitive.fact_id)
    draft.presets[0].opening = draft.facts[2].patient_wording
    sensitive.initial_response = draft.facts[2].patient_wording
    sensitive.suitable_approaches.clear()
    draft.rules.append(sensitive.model_copy(update={"id": uuid4()}))
    unknown = next(f for f in draft.facts if f.knowledge == "not_known")
    unknown.patient_wording = "It is Brand X."
    unknown.uncertainty_note = ""
    draft.objectives[1].public_focus = draft.objectives[0].public_focus
    draft.objectives[1].demonstrated = ""
    paths = {e.path for e in playable_checks(draft)}
    assert paths >= {"/draft/presets/0/opening_fact_ids/1", "/draft/presets/0/opening",
                     "/draft/rules/2/initial_response", "/draft/rules/2/suitable_approaches",
                     "/draft/rules/7/fact_id", "/draft/facts/5/uncertainty_note", "/draft/facts/5/patient_wording",
                     "/draft/objectives/1/demonstrated", "/draft/objectives/1/public_focus"}


def test_assets_and_studio_access(monkeypatch):
    client, key = new_case(monkeypatch)
    for path in ("/v1/studio/case", "/v1/studio/assets"):
        assert client.get(path, headers=headers(key, "learner")).status_code == 403
        assert client.get(path, headers=headers(uuid4())).status_code == 404
    response = client.get("/v1/studio/assets")
    voice, = response.json()["voices"]
    assert voice["language"] == "en" and "fixture" in voice["label"]
    assert client.get(voice["sample_url"]).headers["content-type"] == "audio/mpeg"
    portrait, = response.json()["portraits"]
    assert client.get(portrait["url"], headers=headers(key, "learner")).status_code == 200
