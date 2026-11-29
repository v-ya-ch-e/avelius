import os
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import text

from avelius_contracts import v2
from avelius_contracts.access import STUDIO_COOKIE
from avelius_contracts.examples import example_v2
from app.db import transaction
from app.legacy_mapping import Manifest, run_import
from app.main import app
from app.path_authoring import apply_lesson_layout, legacy_lesson_layout
from app.seed import seed_path
from test_path_authoring import grants

ORIGIN = "https://avelius.example"
STUDIO = {"Origin": ORIGIN, "X-Avelius-Studio": "1"}
PASSWORD = "Velvet salamanders test a stethoscope 44"


@pytest.fixture
def live_accounts(monkeypatch):
    for name, value in {
        "AVELIUS_ACCOUNTS_ENABLED": "1", "AVELIUS_SIGNUP_ENABLED": "1", "AVELIUS_ENROLLMENT_OPEN": "1",
        "AVELIUS_STUDIO_ORIGIN": ORIGIN, "AVELIUS_ACCOUNT_SIGNING_KEY": b64encode(bytes(reversed(range(32)))).decode(),
        "AVELIUS_ACCOUNT_PROTECTION_KEY": Fernet.generate_key().decode(),
        "AVELIUS_INVITE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    }.items():
        monkeypatch.setenv(name, value)

    def client(role=None, identity=None):
        host = ".".join(("10", *(str(value) for value in uuid4().bytes[:3])))
        c = TestClient(app, base_url=ORIGIN, client=(host, 10000), headers=STUDIO if role == "studio" else {})
        if role:
            identity = identity or {"display_name": "Fictional Player", "email": f"{uuid4()}@avelius.example"}
            answer = c.post(f"/v2/auth/{role}/register", json={"password": PASSWORD, **identity}).raise_for_status().json()
            if role == "learner":
                c.headers["Authorization"] = f"Bearer {answer['access_token']}"
        return c

    return client


def operation():
    return {"Idempotency-Key": str(uuid4())}


def test_private_results_roster_is_owner_scoped(live_accounts):
    owner, outsider = live_accounts("studio"), live_accounts("studio")
    student = live_accounts("learner", {"display_name": "Fictional Student", "email": f"{uuid4()}@avelius.example"})
    peer = live_accounts("learner")
    path_id = owner.post("/v2/studio/paths", json={"title": "Results class"}, headers=operation()).raise_for_status().json()["path_id"]
    invite = owner.post(f"/v2/studio/paths/{path_id}/invite", json={"action": "create"}, headers=operation()).raise_for_status().json()
    student.post("/v2/enrollment/enroll", json={"code": invite["code"]}).raise_for_status()
    account = student.get("/v2/auth/learner/session").raise_for_status().json()["account"]

    resolver = "/internal/v2/auth/resolve"
    service = {"Authorization": f"Bearer {os.environ['SERVICE_TOKEN']}"}
    body = {"credential": owner.cookies[STUDIO_COOKIE], "kind": "studio", "path_id": path_id}
    transport = live_accounts()
    assert transport.post(resolver, json=body).status_code == 401
    ordinary = transport.post(resolver, headers=service, json=body).raise_for_status().json()
    assert "course_roster" not in ordinary
    scoped = body | {"include_course_roster": True, "role": "educator"}
    enrolled = transport.post(resolver, headers=service, json=scoped).raise_for_status().json()["course_roster"]
    assert enrolled == [{"subject": account["subject"], "display_name": "Fictional Student"}]
    assert transport.post(resolver, headers=service,
                          json=scoped | {"credential": outsider.cookies[STUDIO_COOKIE]}).status_code == 404
    assert transport.post(resolver, headers=service, json=scoped | {"path_id": None}).status_code == 403
    assert transport.post(resolver, headers=service,
                          json=scoped | {"kind": "learner", "credential": peer.headers["Authorization"].split()[1]}).status_code == 403
    with transaction() as session:
        session.execute(text("UPDATE course_enrollments SET active = false WHERE path_id = :path"), {"path": path_id})
    assert "course_roster" not in transport.post(resolver, headers=service, json=scoped).raise_for_status().json()


def test_first_course_invite_rotation_enrollment_and_publication(live_accounts, monkeypatch):
    owner, other = [live_accounts("studio") for _ in range(2)]
    student, visitor = [live_accounts("learner") for _ in range(2)]
    assert not owner.get("/v2/studio/paths").json()["paths"]
    assert student.get("/v2/learner/courses").json() == {"courses": []}
    op = operation()
    body = {"title": "Fictional interviews", "summary": "Practice a first interview."}
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda _: owner.post("/v2/studio/paths", json=body, headers=op), range(2)))
    assert sorted(res.status_code for res in responses) == [200, 201]
    first = responses[0].json()
    assert first == responses[1].json() and first["draft_revision"] == 1
    assert first["draft"]["steps"][0]["mode"] == "exam"
    assert owner.post("/v2/studio/paths", json={"title": "Other"}, headers=op).status_code == 409
    path_id = first["path_id"]
    base = f"/v2/studio/paths/{path_id}"
    assert not other.get("/v2/studio/paths").json()["paths"]
    assert other.get(base + "/draft").status_code == 404
    assert other.put(base + "/draft", json={"base_revision": 1, "draft": first["draft"]}).status_code == 404
    assert other.post(base + "/invite", json={"action": "create"}, headers=operation()).status_code == 404
    assert owner.get(base + "/invite").json()["code"] is None

    creation = operation()
    invitation = owner.post(base + "/invite", json={"action": "create"}, headers=creation).raise_for_status().json()
    assert invitation == owner.get(base + "/invite").json()
    assert invitation == owner.post(base + "/invite", json={"action": "create"}, headers=creation).json()
    code = {"code": invitation["code"]}
    resolve, enroll = "/v2/enrollment/invites/resolve", "/v2/enrollment/enroll"
    preview = live_accounts().post(resolve, json=code).raise_for_status().json()
    assert preview == {"path_id": path_id, "title": body["title"], "publication_id": None, "enrolled": False}
    assert live_accounts().post(enroll, json=code).status_code == 401
    with ThreadPoolExecutor(2) as pool:
        membership = list(pool.map(lambda _: student.post(enroll, json=code).raise_for_status().json(), range(2)))
    assert membership == [{**preview, "enrolled": True}] * 2
    assert student.get("/v2/learner/courses").json() == {"courses": membership[:1]}
    assert student.post(resolve, json=code).json()["enrolled"] is True
    assert student.get(f"/v2/paths/{path_id}").status_code == 404
    replace_key = operation()
    replacement = owner.post(base + "/invite", json={"action": "replace"}, headers=replace_key).raise_for_status().json()
    assert replacement["code"] != invitation["code"]
    assert replacement == owner.post(base + "/invite", json={"action": "replace"}, headers=replace_key).json()
    assert owner.post(base + "/invite", json={"action": "create"}, headers=creation).json()["error"]["code"] == "invite_changed"
    assert visitor.post(enroll, json=code).json()["error"]["code"] == "invite_unavailable"
    assert student.get("/v2/learner/courses").json() == {"courses": membership[:1]}
    assert visitor.get("/v2/learner/courses").json() == {"courses": []}
    monkeypatch.setenv("AVELIUS_ENROLLMENT_OPEN", "0")
    assert visitor.post(enroll, json={"code": replacement["code"]}).status_code == 503
    assert student.post(enroll, json={"code": replacement["code"]}).json() == membership[0]

    characters = []
    for source in example_v2("characters"):
        character = {**source, "id": str(uuid4())}
        owner.post("/v2/studio/characters", json=character).raise_for_status()
        assert other.get(f"/v2/studio/characters/{character['id']}").status_code == 404
        characters.append(character)
    draft = {**example_v2("draft"), "title": body["title"]}
    original_character_ids = [source["id"] for source in example_v2("characters")]
    for step in draft["steps"]:
        step["character_id"] = characters[original_character_ids.index(step["character_id"])]["id"]
    drafted = v2.PathDraft.model_validate(draft)
    apply_lesson_layout(drafted, legacy_lesson_layout((step.id, step.clinical_area) for step in drafted.steps))
    saved = owner.put(base + "/draft", json={"base_revision": 1, "draft": drafted.model_dump(mode="json")})
    assert saved.status_code == 200, saved.json()
    published = owner.post(base + "/publications", json={"draft_revision": 2}).raise_for_status().json()
    publication_id = published["publication_id"]
    assert student.get("/v2/learner/courses").json()["courses"][0]["publication_id"] == publication_id
    assert student.get(f"/v2/paths/{path_id}").json()["publication_id"] == publication_id
    assert visitor.get(f"/v2/paths/{path_id}").status_code == 404
    assert other.get(base + "/publications").status_code == 404
    assert live_accounts().get(base + "/draft", headers=grants(UUID(path_id))).status_code == 404
    with transaction() as session:
        assert session.scalar(text("SELECT count(*) FROM course_enrollments WHERE path_id = :path"),
                              {"path": path_id}) == 1

    monkeypatch.setenv("AVELIUS_ENROLLMENT_OPEN", "1")
    gate = Barrier(2)

    def rotate():
        gate.wait()
        return owner.post(base + "/invite", json={"action": "replace"}, headers=operation())

    def redeem_old():
        gate.wait()
        return visitor.post(enroll, json={"code": replacement["code"]})

    with ThreadPoolExecutor(2) as pool:
        rotation, redemption = pool.submit(rotate), pool.submit(redeem_old)
        assert rotation.result().status_code == 200
        redeemed = redemption.result()
    assert redeemed.status_code in {200, 404}
    after_race = visitor.get("/v2/learner/courses").json()["courses"]
    assert len(after_race) == (1 if redeemed.status_code == 200 else 0)
    assert visitor.post(enroll, json={"code": replacement["code"]}).status_code == 404


def test_reviewed_legacy_mapping_reuses_subject_and_preserves_publication(live_accounts):
    legacy_password = "Velvet salamanders test a stethoscope"
    path, archive = uuid4(), uuid4()
    teacher_sub, learner_sub = f"legacy-teacher-{uuid4()}", f"legacy-student-{uuid4()}"
    teacher_email, learner_email = [f"{uuid4()}@avelius.example" for _ in range(2)]
    with transaction() as session:
        assert seed_path(session, path)
    characters = [item["id"] for item in example_v2("characters")]
    educator = live_accounts()
    legacy = grants(path, characters, subject=teacher_sub)
    route = f"/v2/studio/paths/{path}"
    publication = educator.post(route + "/publications", json={"draft_revision": 1}, headers=legacy).raise_for_status().json()
    manifest = Manifest.model_validate({
        "version": 1,
        "mappings": [
            {"legacy_subject": learner_sub, "role": "learner", "display_name": "Fictional Learner", "email": learner_email,
             "enrolled_paths": [path], "archive_grants": [archive]},
            {"legacy_subject": teacher_sub, "role": "educator", "display_name": "Fictional Teacher", "email": teacher_email,
             "owned_paths": [path], "character_grants": characters},
        ],
    })
    assert run_import(manifest, "dry-run")["to_stage"] == 2
    assert run_import(manifest, "stage", lambda _: legacy_password)["staged"] == 2
    assert run_import(manifest, "stage", lambda _: pytest.fail("Staging repeated accounts must skip passwords."))["staged"] == 2
    student = live_accounts()
    login = {"email": learner_email, "password": legacy_password}
    assert student.post("/v2/auth/learner/login", json=login).status_code == 401
    assert educator.get(route + "/draft", headers=legacy).status_code == 200
    assert run_import(manifest, "cutover") == run_import(manifest, "cutover")
    assert educator.get(route + "/draft", headers=legacy).status_code == 401
    assert educator.get(route + "/draft", headers=grants(path, characters)).status_code == 200
    auth = student.post("/v2/auth/learner/login", json=login).raise_for_status().json()
    assert auth["account"]["subject"] == learner_sub
    student.headers["Authorization"] = f"Bearer {auth['access_token']}"
    assert student.get(f"/v2/paths/{path}").json()["publication_id"] == publication["publication_id"]
    assert len(student.get("/v2/learner/courses").json()["courses"]) == 1
    linked = educator.post("/v2/auth/studio/login", headers=STUDIO,
                           json={"email": teacher_email, "password": legacy_password}).raise_for_status().json()
    assert linked["account"]["subject"] == teacher_sub
    assert educator.get(route + "/publications").json()["items"] == [publication]
