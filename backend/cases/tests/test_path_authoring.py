from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from avelius_contracts.examples import example_v2
from app.db import transaction
from app.main import app
from app.models import PathHead, PathRevision
from app.seed import seed_path


def grants(path, chars=(), role="educator", subject=None):
    now = datetime.now(UTC)
    claims = dict(sub=subject or f"fictional-{role}-{path}", role=role, iss="avelius-team", aud="avelius-api", iat=now,
                  exp=now + timedelta(minutes=2), case_ids=[], path_ids=[str(path)],
                  character_ids=list(map(str, chars)))
    return {"Authorization": "Bearer " + jwt.encode(claims, Ed25519PrivateKey.from_private_bytes(bytes(range(32))),
                                                   algorithm="EdDSA")}


@pytest.fixture
def authored_path():
    path_id = uuid4()
    with transaction() as session:
        assert seed_path(session, path_id)
    chars = [c["id"] for c in example_v2("characters")]
    client = TestClient(app, headers=grants(path_id, chars))
    return client, path_id, f"/v2/studio/paths/{path_id}/draft"


def test_unused_path_grant_can_create_one_draft():
    path_id = uuid4()
    client = TestClient(app, headers=grants(path_id))
    catalogue_url = "/v2/studio/paths"
    url = f"{catalogue_url}/{path_id}/draft"
    assert client.get(catalogue_url).json()["available_path_ids"] == [str(path_id)]
    data = dict(base_revision=0, draft=dict(title="New course", cases=[], steps=[]))
    assert client.put(url, headers=grants(uuid4()), json=data).status_code == 404
    assert client.put(url, json=data).status_code == 200
    assert client.put(url, json=data).status_code == 409
    catalogue = client.get(catalogue_url).json()
    assert catalogue["available_path_ids"] == []
    assert catalogue["paths"][0]["path_id"] == str(path_id)


def test_scoped_creation_assignment_and_seed_preservation(authored_path):
    client, path_id, url = authored_path
    saved = client.get(url).json()
    assert saved["current_publication_id"] is None
    draft = saved["draft"]
    assert [s["mode"] for s in draft["steps"]] == ["practice", "practice", "exam"]
    assert len(client.get("/v2/studio/characters").json()) == 2
    catalogue = client.get("/v2/studio/paths").json()
    assert catalogue["current_path_id"] == str(path_id)
    assert catalogue["paths"] == [dict(path_id=str(path_id), title=draft["title"], description="",
                                       practice_count=2, exam_count=1, status="draft")]
    assert client.get("/v2/studio/paths", headers=grants(uuid4())).json()["paths"] == []
    assert {v["key"] for v in client.get("/v2/studio/assets").json()["voices"]} == {"maya", "lina", "alex"}
    assert client.get(url, headers=grants(uuid4())).status_code == 404
    assert client.get(url, headers=grants(path_id, role="learner")).status_code == 403
    step = draft["steps"][0]
    step["character_id"] = draft["steps"][1]["character_id"]
    draft["steps"][1]["lesson_id"] = step["lesson_id"]
    draft["steps"][:2] = reversed(draft["steps"][:2])
    draft["cases"][1]["opening"] = "What should I expect afterwards?"
    request = dict(base_revision=1, draft=draft)
    assert client.put(url, headers=grants(path_id), json=request).status_code == 404
    with ThreadPoolExecutor(2) as pool:
        edits = list(pool.map(lambda _: client.put(url, json=request), range(2)))
    assert sorted(e.status_code for e in edits) == [200, 409]
    result = client.get(url).json()
    assert result["draft_revision"] == 2
    assert result["draft"]["steps"][1] == step
    assert [c["revision"] for c in result["draft"]["cases"]] == [1, 2]
    with transaction() as session:
        assert not seed_path(session, path_id)
        assert session.get(PathHead, path_id).current_publication_id is None
        assert session.get(PathRevision, (path_id, 1)).document["steps"][0]["id"] == step["id"]
    assert client.get(url).json() == result


def test_invalid_local_references_and_reusable_character(authored_path):
    client, path_id, url = authored_path
    source = client.get(url).json()["draft"]
    source["steps"][0]["objectives"][0]["reaction_ids"] = [str(uuid4())]
    invalid = client.put(url, json={"base_revision": 1, "draft": source})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["fields"][0]["path"] == "/draft/steps/0/objectives/0"
    key = uuid4()
    character = {**example_v2("characters")[0], "id": str(key)}
    assert client.post("/v2/studio/characters", headers=grants(path_id, role="learner"),
                       json=character).status_code == 403
    auth = grants(path_id, subject=str(key))
    assert client.post("/v2/studio/characters", headers=auth, json=character).status_code == 201
    assert client.post("/v2/studio/characters", headers=auth, json=character).status_code == 200
    char_url = f"/v2/studio/characters/{key}"
    updated = client.put(char_url, headers=auth, json={**character, "voice_key": "alex"})
    assert updated.json()["revision"] == 2
    assert client.put(char_url, headers=auth, json=character).status_code == 409
    assert client.get(char_url).status_code == 404


def test_create_empty_path_then_save_incomplete_draft():
    path = uuid4()
    client = TestClient(app, headers=grants(path))
    url = f"/v2/studio/paths/{path}/draft"
    source = {"schema_version": 2, "title": "New path", "cases": [], "steps": []}
    saved = client.put(url, json={"base_revision": 0, "draft": source})
    assert saved.status_code == 200 and saved.json()["draft_revision"] == 1
    assert client.put(url, json={"base_revision": 0, "draft": source}).status_code == 409



def test_live_seed_omits_fixture_probes_and_retains_saved_source(monkeypatch):
    path = uuid4()
    monkeypatch.setenv("LOCAL_HTTP", "0")
    with transaction() as session:
        assert seed_path(session, path)
        document = session.get_one(PathRevision, (path, 1)).document
        assert not any("PRIVATE_V2" in str(x) for x in (document["cases"], document["steps"]))
        assert document["steps"][-1]["objectives"][0]["demonstrated"] == "Use an open question to invite a concern."
    monkeypatch.setenv("LOCAL_HTTP", "1")
    with transaction() as session:
        assert not seed_path(session, path)
        assert session.get_one(PathRevision, (path, 1)).document == document
