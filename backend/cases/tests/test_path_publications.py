import os
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from uuid import UUID, uuid4

import pytest
from avelius_contracts import v2
from fastapi.testclient import TestClient

from app.db import transaction
from app.main import app
from app.models import PathPublication, PathRevision
from test_path_authoring import authored_path, grants


@pytest.fixture
def service():
    return {"Authorization": "Bearer " + os.environ["SERVICE_TOKEN"]}


def test_publication_and_private_assignment(authored_path, service):
    client, key, draft_url = authored_path
    base = f"/v2/studio/paths/{key}"
    draft = client.get(draft_url).json()
    assert draft["checks"] == []
    assert client.get(base + "/preview", params={"draft_revision": 1}).status_code == 404
    with ThreadPoolExecutor(2) as pool:
        both = list(pool.map(lambda _: client.post(base + "/publications", json={"draft_revision": 1}), range(2)))
    assert sorted(r.status_code for r in both) == [200, 201]
    assert both[0].json() == both[1].json()
    pub = both[0].json()["publication_id"]
    assert client.get(base + "/publications", params={"draft_revision": 1}).json()["items"] == [both[0].json()]
    learner = TestClient(app, headers=grants(key, role="learner"))
    before = learner.get(f"/v2/paths/{key}", params={"publication_id": pub}).raise_for_status()
    assert before.headers["cache-control"] == "no-store"
    assert "EXAM_PRIVATE" not in before.text and "ACTOR_PRIVATE" not in before.text
    path = before.json()
    assert path["publication_id"] == pub and len(path["steps"]) == 3
    assert [s["clinical_area"] for s in path["steps"]] == ["Chronic disease care", "Follow-up care", "Follow-up care"]
    public_exam = path["steps"][-1]
    assert "objectives" not in public_exam
    assert public_exam["patient_name"] == "Unknown patient" and public_exam["portrait_key"] == "neutral"
    assert public_exam["title"] == "Final patient call" and public_exam["topic"] == "Exam"
    mara, leyla, exam = [row["step_id"] for row in path["steps"]]
    assert [lesson["step_ids"] for lesson in path["lessons"]] == [[mara], [leyla, exam]]
    internal = f"/internal/v2/paths/{key}/steps/{mara}/resolve"
    assert learner.post(internal, json=dict(expected_publication_id=pub)).status_code == 401
    pin = v2.Bundle.model_validate(client.post(internal, headers=service, json=dict(expected_publication_id=pub)).json())
    assert pin.brief.mode == "practice" and pin.actor.name == pin.brief.patient_name
    assert "ACTOR_PRIVATE" in pin.actor.model_dump_json() and "clinician_truth" not in pin.actor.model_dump_json()
    assert "objectives" not in pin.actor.model_dump_json()
    editor_review = base + f"/steps/{mara}/assignment"
    assert client.get(editor_review, params={"draft_revision": 1}).json()["actor"] == pin.actor.model_dump(mode="json")
    assert learner.get(editor_review, params={"draft_revision": 1}).status_code == 403
    exam_pin = client.post(f"/internal/v2/paths/{key}/steps/{exam}/resolve", headers=service,
                          json=dict(expected_publication_id=pub)).json()
    assert exam_pin["actor"]["name"] == exam_pin["brief"]["patient_name"] != "Unknown patient"
    exam_meta = f"/internal/v2/paths/{key}/publications/{pub}/steps/{exam}/objectives"
    assert "EXAM_PRIVATE" in client.get(exam_meta, headers=service).text
    # Reassign the same medication case to a different character and raise difficulty.
    newer = draft["draft"]
    newer["steps"][0]["character_id"] = newer["steps"][1]["character_id"]
    newer["steps"][0]["difficulty_override"] = "challenging"
    newer["lessons"][0]["title"] = "Primary care"
    assert client.put(draft_url, json={"base_revision": 1, "draft": newer}).status_code == 200
    assert learner.get(f"/v2/paths/{key}").json()["lessons"] == path["lessons"]
    pub2 = client.post(base + "/publications", json={"draft_revision": 2}).json()["publication_id"]
    assert pub2 != pub
    assert learner.get(f"/v2/paths/{key}").json()["steps"][0]["clinical_area"] == "Primary care"
    assert client.post(internal, headers=service, json=dict(expected_publication_id=pub)).status_code == 409
    assert learner.get(f"/v2/paths/{key}", params={"publication_id": pub}).status_code == 409
    new_pin = v2.Bundle.model_validate(client.post(internal, headers=service, json=dict(expected_publication_id=pub2)).json())
    assert new_pin.actor.name == "Leyla Demir" and new_pin.actor.difficulty == "challenging"
    assert new_pin.case_id == pin.case_id and new_pin.assessment == pin.assessment and new_pin.actor.facts == pin.actor.facts
    assert client.get(f"/internal/v2/paths/{key}/publications/{pub}", headers=service).json() == {
        k: v for k, v in path.items() if k != "lessons"
    }


def test_publication_rejects_oversized_disclosure_rules_but_keeps_the_draft(authored_path):
    client, _, draft_url = authored_path
    draft = client.get(draft_url).raise_for_status().json()["draft"]
    facts = draft["cases"][0]["facts"]
    original_rules = [{name: fact[name] for name in ("approaches", "boundaries")} for fact in facts]
    for fact in facts:
        fact.update(approaches=["A" * 2000] * 12, boundaries=["B" * 2000] * 12)
    saved = client.put(draft_url, json={"base_revision": 1, "draft": draft}).raise_for_status().json()
    assert saved["draft_revision"] == 2
    assert [check["path"] for check in saved["checks"]] == ["/draft/cases/0/facts"]
    publication_url = draft_url.replace("/draft", "/publications")
    assert client.post(publication_url, json={"draft_revision": 2}).status_code == 422
    for fact, original in zip(saved["draft"]["cases"][0]["facts"], original_rules, strict=True):
        fact.update(original)
    restored = client.put(draft_url, json={"base_revision": 2, "draft": saved["draft"]}).raise_for_status().json()
    assert restored["checks"] == []
    assert client.post(publication_url, json={"draft_revision": 3}).status_code == 201


def test_lesson_membership_order_and_readiness(authored_path):
    client, key, url = authored_path
    draft = client.get(url).json()["draft"]
    first, final = draft["lessons"]
    extra = {"id": str(uuid4()), "title": final["title"]}
    draft["lessons"] = [extra, first, final]
    duplicate = {**draft, "lessons": [extra, first, final, extra]}
    assert client.put(url, json={"base_revision": 1, "draft": duplicate}).status_code == 422

    first_step, second_step, exam = draft["steps"]
    first_step["lesson_id"] = str(uuid4())
    invalid = client.put(url, json={"base_revision": 1, "draft": draft})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["fields"][0]["path"] == "/draft/steps/0/lesson_id"
    first_step["lesson_id"] = first["id"]
    pending = client.put(url, json={"base_revision": 1, "draft": draft}).raise_for_status().json()
    assert [check["path"] for check in pending["checks"]] == ["/draft/lessons/0"]
    publish_url = url.replace("/draft", "/publications")
    assert client.post(publish_url, json={"draft_revision": 2}).status_code == 422

    second_step["lesson_id"] = extra["id"]
    saved = client.put(url, json={"base_revision": 2, "draft": draft}).raise_for_status().json()
    assert saved["checks"] == []
    assert [step["id"] for step in saved["draft"]["steps"]] == [second_step["id"], first_step["id"], exam["id"]]
    assert client.get(url).json() == saved
    old_studio = {**draft, "steps": [{k: v for k, v in step.items() if k != "lesson_id"} for step in draft["steps"]]}
    del old_studio["lessons"]
    assert client.put(url, json={"base_revision": 3, "draft": old_studio}).status_code == 422
    assert client.post(publish_url, json={"draft_revision": 3}).status_code == 201
    learner = TestClient(app, headers=grants(key, role="learner"))
    course = learner.get(f"/v2/paths/{key}").raise_for_status().json()
    assert [item["id"] for item in course["lessons"]] == [extra["id"], first["id"], final["id"]]
    assert [item["step_ids"] for item in course["lessons"]] == [[second_step["id"]], [first_step["id"]], [exam["id"]]]

    with transaction() as session:
        stored = session.get_one(PathRevision, (key, 3))
        assert stored.lesson_layout == course["lessons"]
        assert "lessons" not in stored.document and "lesson_id" not in stored.document["steps"][0]

    draft["lessons"] = [first, extra, final]
    renamed = client.put(url, json={"base_revision": 3, "draft": draft}).raise_for_status().json()
    assert [step["id"] for step in renamed["draft"]["steps"]] == [first_step["id"], second_step["id"], exam["id"]]
    assert learner.get(f"/v2/paths/{key}").raise_for_status().json() == course


def test_blocked_draft_keeps_existing_publication(authored_path):
    client, key, url = authored_path
    base = f"/v2/studio/paths/{key}"
    old = client.post(base + "/publications", json={"draft_revision": 1}).json()
    source = client.get(url).json()["draft"]
    source["cases"][0]["required_patient_name"] = "A different patient"
    source["steps"][-1]["objectives"] = []
    saved = client.put(url, json=dict(base_revision=1, draft=source))
    assert {e["path"] for e in saved.json()["checks"]} == {"/draft/steps/0/character_id", "/draft/steps/2/objectives"}
    assert client.post(base + "/publications", json={"draft_revision": 2}).status_code == 422
    learner = TestClient(app, headers=grants(key, role="learner"))
    assert learner.get(f"/v2/paths/{key}").json()["publication_id"] == old["publication_id"]
    assert client.get("/v2/studio/paths").json()["paths"][0]["status"] == "draft"


def test_disclosure_readiness_only_checks_assigned_cases(authored_path):
    client, key, url = authored_path
    publish_url = url.replace("/draft", "/publications")
    draft = client.get(url).raise_for_status().json()["draft"]
    unused = deepcopy(draft["cases"][0])
    unused["id"] = str(uuid4())
    unused["facts"][0].update(disclosure="when_asked", approaches=[])
    draft["cases"].append(unused)

    saved = client.put(url, json={"base_revision": 1, "draft": draft}).raise_for_status().json()
    assert saved["draft"]["cases"][-1] == unused
    assert saved["checks"] == []
    live = client.post(publish_url, json={"draft_revision": 2}).raise_for_status().json()["publication_id"]
    with transaction() as session:
        snapshot = session.get_one(PathPublication, UUID(live)).snapshot
        assert all(bundle["case_id"] != unused["id"] for bundle in snapshot["assignments"].values())

    draft["steps"][0]["case_id"] = unused["id"]
    blocked = client.put(url, json={"base_revision": 2, "draft": draft}).raise_for_status().json()
    assert [issue["path"] for issue in blocked["checks"]] == [
        f"/draft/cases/{len(draft['cases']) - 1}/facts/0/approaches",
    ]
    assert client.post(publish_url, json={"draft_revision": 3}).status_code == 422
    learner = TestClient(app, headers=grants(key, role="learner"))
    assert learner.get(f"/v2/paths/{key}").raise_for_status().json()["publication_id"] == live


def test_lesson_description_is_part_of_the_published_revision(authored_path):
    client, key, url = authored_path
    publish = url.replace("/draft", "/publications")
    learn = f"/v2/paths/{key}"
    learner = TestClient(app, headers=grants(key, role="learner"))
    client.post(publish, json={"draft_revision": 1}).raise_for_status()
    assert "description" not in learner.get(learn).raise_for_status().json()["lessons"][0]

    draft = client.get(url).raise_for_status().json()["draft"]
    lesson = draft["lessons"][0]
    lesson["description"] = "x" * 401
    rejected = client.put(url, json={"base_revision": 1, "draft": draft})
    assert rejected.status_code == 422
    assert rejected.json()["error"]["fields"][0]["path"] == "/draft/lessons/0/description"

    description = "Explore routines so you can understand practical barriers.\nReview open questions first."
    lesson["description"] = f"  {description}  "
    saved = client.put(url, json={"base_revision": 1, "draft": draft}).raise_for_status().json()
    assert saved["draft"]["lessons"][0]["description"] == description
    assert client.get(url).raise_for_status().json() == saved
    assert "description" not in learner.get(learn).raise_for_status().json()["lessons"][0]
    client.post(publish, json={"draft_revision": 2}).raise_for_status()
    published_lesson = learner.get(learn).raise_for_status().json()["lessons"][0]
    assert published_lesson["id"] == lesson["id"]
    assert published_lesson["description"] == description

    del lesson["description"]
    lesson["title"] = "Daily routines"
    older_studio = client.put(url, json={"base_revision": 2, "draft": draft}).raise_for_status().json()
    assert older_studio["draft"]["lessons"][0]["description"] == description
    with transaction() as session:
        stored = session.get_one(PathRevision, (key, 3))
        assert "description" not in stored.lesson_layout[0]
        assert stored.lesson_descriptions == {lesson["id"]: description}

    lesson["description"] = " "
    cleared = client.put(url, json={"base_revision": 3, "draft": draft}).raise_for_status().json()
    assert cleared["draft"]["lessons"][0]["description"] == ""
    assert learner.get(learn).raise_for_status().json()["lessons"][0] == published_lesson
    client.post(publish, json={"draft_revision": 4}).raise_for_status()
    assert learner.get(learn).raise_for_status().json()["lessons"][0]["description"] == ""


def test_review_model_selection_is_pinned_per_step(authored_path, service, monkeypatch):
    client, key, draft_url = authored_path
    publish_url = draft_url.replace("/draft", "/publications")
    luna, astra = "gpt-6-luna", "gpt-6.2-astra"

    def resolve(step, **selector):
        url = f"/internal/v2/paths/{key}/steps/{step['id']}/resolve"
        return client.post(url, headers=service, json=selector).raise_for_status().json()

    monkeypatch.setenv("AVELIUS_REVIEW_MODELS", f"{luna}, {astra}")
    monkeypatch.setenv("AVELIUS_REVIEWER_POLICY_VERSION", f"communication-v2/{astra}")
    old = client.post(publish_url, json={"draft_revision": 1}).json()["publication_id"]

    monkeypatch.setenv("AVELIUS_REVIEWER_POLICY_VERSION", f"communication-v2/{luna}")
    assets = client.get("/v2/studio/assets").json()
    assert assets["review_models"] == {"default": luna, "models": [luna, astra]}
    learner = grants(key, role="learner")
    assert client.get("/v2/studio/assets", headers=learner).status_code == 403

    draft = client.get(draft_url).json()["draft"]
    first = draft["steps"][0]
    assert resolve(first, expected_publication_id=old)["reviewer_policy_version"] == f"communication-v2/{astra}"
    assert "review_model" not in first
    first["review_model"] = "unapproved-model"
    rejected = client.put(draft_url, json={"base_revision": 1, "draft": draft})
    assert rejected.status_code == 422
    assert rejected.json()["error"]["fields"][0]["path"] == "/draft/steps/0/review_model"

    first["review_model"] = astra
    client.put(draft_url, json={"base_revision": 1, "draft": draft}).raise_for_status()
    # A save from the previous Studio client omits the new field.
    del first["review_model"]
    saved = client.put(draft_url, json={"base_revision": 2, "draft": draft}).raise_for_status().json()
    assert saved["draft"]["steps"][0]["review_model"] == astra
    with transaction() as session:
        stored = session.get_one(PathRevision, (key, 3))
        assert "review_model" not in stored.document["steps"][0]
        assert stored.review_model_overrides == {first["id"]: astra}
    new = client.post(publish_url, json={"draft_revision": 3}).raise_for_status().json()["publication_id"]

    second = draft["steps"][1]
    assert resolve(first, expected_publication_id=new)["reviewer_policy_version"] == f"communication-v2/{astra}"
    assert resolve(second, expected_publication_id=new)["reviewer_policy_version"] == f"communication-v2/{luna}"
    public = client.get(f"/v2/paths/{key}", headers=learner, params={"publication_id": new}).raise_for_status()
    assert luna not in public.text and astra not in public.text

    monkeypatch.setenv("AVELIUS_REVIEW_MODELS", luna)
    assert client.get(draft_url).json()["checks"][0]["path"] == "/draft/steps/0/review_model"
    assignment_url = draft_url.replace("/draft", f"/steps/{first['id']}/assignment")
    assert client.get(assignment_url, params={"draft_revision": 3}).status_code == 422
    first["review_model"] = None
    reset = client.put(draft_url, json={"base_revision": 3, "draft": draft}).raise_for_status().json()
    assert "review_model" not in reset["draft"]["steps"][0]
    pub4 = client.post(publish_url, json={"draft_revision": 4}).raise_for_status().json()["publication_id"]
    assert resolve(first, expected_publication_id=pub4)["reviewer_policy_version"] == f"communication-v2/{luna}"
    with transaction() as session:
        archived = session.get_one(PathPublication, UUID(new)).snapshot["assignments"][first["id"]]
        assert archived["reviewer_policy_version"] == f"communication-v2/{astra}"


def test_concurrent_character_edit_and_publication(authored_path, service):
    client, key, url = authored_path
    source = client.get(url).json()["draft"]
    char = dict(client.get("/v2/studio/characters").json()[0], id=str(uuid4()), name="Riley Green")
    assert client.post("/v2/studio/characters", json=char).status_code == 201
    source["steps"][0]["character_id"] = char["id"]
    assert client.put(url, json=dict(base_revision=1, draft=source)).status_code == 200
    publication_url = url.replace("/draft", "/publications")
    with ThreadPoolExecutor(2) as pool:
        changed = pool.submit(client.put, "/v2/studio/characters/" + char["id"], json={**char, "name": "Riley Park"})
        publishing = pool.submit(client.post, publication_url, json={"draft_revision": 2})
        assert changed.result().json()["revision"] == 2
        result = publishing.result()
    if result.status_code == 201:
        step_id = source["steps"][0]["id"]
        frozen = client.post(f"/internal/v2/paths/{key}/steps/{step_id}/resolve", headers=service,
                             json=dict(expected_publication_id=result.json()["publication_id"]))
        assert frozen.json()["actor"]["name"] == "Riley Green" and frozen.json()["character_revision"] == 1
    else:
        assert result.status_code == 409
    assert client.get(url).json()["checks"][0]["code"] == "stale"
    assignment_url = url.replace("/draft", f"/steps/{source['steps'][0]['id']}/assignment")
    assert client.get(assignment_url, params={"draft_revision": 2}).status_code == 409
    source["steps"][0]["character_revision"] = 2
    assert client.put(url, json=dict(base_revision=2, draft=source)).status_code == 200
    assert client.post(publication_url, json={"draft_revision": 3}).status_code == 201



def test_catalogue_marks_changed_character_and_repaired_assignment(authored_path):
    client, key, url = authored_path
    source = client.get(url).json()["draft"]
    char = dict(client.get("/v2/studio/characters").json()[0], id=str(uuid4()))
    assert client.post("/v2/studio/characters", json=char).status_code == 201
    source["steps"][0]["character_id"] = char["id"]
    client.put(url, json=dict(base_revision=1, draft=source)).raise_for_status()
    publish = url.replace("/draft", "/publications")
    client.post(publish, json={"draft_revision": 2}).raise_for_status()
    assert client.get("/v2/studio/paths").json()["paths"][0]["status"] == "published"
    char["default_difficulty"] = "challenging"
    client.put("/v2/studio/characters/" + char["id"], json=char).raise_for_status()
    assert client.get("/v2/studio/paths").json()["paths"][0]["status"] == "draft"
    assert client.get(url).json()["checks"][0]["path"] == "/draft/steps/0/character_revision"
    source["steps"][0]["character_revision"] = 2
    client.put(url, json=dict(base_revision=2, draft=source)).raise_for_status()
    client.post(publish, json={"draft_revision": 3}).raise_for_status()
    assert client.get("/v2/studio/paths").json()["paths"][0]["status"] == "published"
