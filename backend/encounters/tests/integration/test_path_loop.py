"""Public HTTPS, WebSocket, Postgres and worker acceptance using synthetic audio."""
import json
import runpy
from uuid import uuid4

import pytest
from websockets.exceptions import ConnectionClosed, InvalidStatus

from .harness import BACKEND, Stack, wait_for
from .path_client import PATH, STEPS, private_free, proxied_path


@pytest.fixture(scope="module")
def path_client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("path-proxy")
    with proxied_path(Stack(tmp), tmp) as client:
        yield client


def test_mara_publish_call_correct_review_and_studio(path_client):
    p, s = path_client, path_client.stack
    probe = runpy.run_path(str(BACKEND.parent / "deploy/verify_serving.py"))["verify"]
    probe(s.urls["encounters"], s.learner, context=s.tls_context)
    draft, pub = p.publish()
    assert p.learn()["publication_id"] == pub
    key = uuid4()
    attempt = p.start(0, pub, key)
    aid = attempt["id"]
    assert p.start(0, pub, key)["id"] == aid
    assert s.c("GET", f"/internal/v2/paths/{PATH}/publications/{pub}", expect=404).status_code == 404
    assert p.detail(aid)["review"] is None
    media_path = f"/v2/attempts/{aid}/media"
    with pytest.raises(InvalidStatus):
        with p.socket(media_path, origin="https://unapproved.example"):
            pass
    with p.socket(media_path) as ws:
        ws.send(json.dumps({"type":"audio","seq":0,"pcm":"AAA="}))
        with pytest.raises(ConnectionClosed):
            ws.recv(timeout=3)
    def republish():
        draft["draft"]["title"] += " (revised)"
        s.c("PUT", p.base + "/draft", auth=p.teacher,
            json={"base_revision": draft["draft_revision"], "draft": draft["draft"]})
        _, new_pub = p.publish()
        assert new_pub != pub
        s.e("POST", "/v2/attempts", auth=p.learner, expect=409, headers={"Idempotency-Key": str(uuid4())},
            json={"path_id": PATH, "step_id": STEPS[0], "expected_publication_id": pub})
    detail = p.call(attempt, 3, cutoff_at=3, on_active=republish)
    assert detail["review"]["score_percent"] == 100
    assert detail["attempt"]["publication_id"] == pub
    rev = detail["review"]["transcript_revision"]
    api = f"/v2/attempts/{aid}"
    before = s.e("GET", api + "/transcript", auth=p.learner, params={"revision": rev}).json()
    assert any(t["interrupted"] and t["text"] == "" for t in before["turns"])
    assert "Yes, that sums it up." not in json.dumps(detail)
    s.e("GET", api, auth=p.peer, expect=404)
    # Only the private provider normalization boundary can correct a student final.
    code = """from uuid import UUID
from app.db import transaction
from app.models_v2 import PathAttempt
from app.stream_evidence import correct_student
import sys
aid = UUID(sys.argv[1])
with transaction() as session:
    provider = session.get(PathAttempt, aid).provider_id
for _ in range(2):
    correct_student(aid, provider, "s_1", 100, "fixture-correction", "Is your routine the same every day?")
"""
    s.compose("stop", "worker")
    s.compose("exec", "-T", "encounters", "python", "-c", code, aid)
    pending = p.detail(aid)
    assert pending["review"] is None and pending["attempt"]["review_status"] == "preparing"
    s.up_ready("worker", options=("--no-deps",))
    final = wait_for(lambda: p.detail(aid), lambda d: d["attempt"]["review_status"] == "available")
    new = final["review"]["transcript_revision"]
    assert new == rev + 1 and final["review"]["score_percent"] == 83
    transcript = s.e("GET", api + "/transcript", auth=p.learner, params={"revision": new}).json()
    assert [t["id"] for t in before["turns"]] == [t["id"] for t in transcript["turns"]]
    studio = p.base + f"/steps/{STEPS[0]}"
    params = {"publication_id": pub}
    inspected = s.e("GET", studio + f"/attempts/{aid}", auth=p.teacher, params=params).json()
    assert inspected["review"] == final["review"] and inspected["pin"]["publication_id"] == pub
    assert len(s.e("GET", studio + "/attempts", auth=p.teacher, params=params).json()["items"]) == 1
    assert s.e("GET", studio + "/stats", auth=p.teacher, params=params).json()["attempt_count"] == 1
    progress = s.e("GET", f"/v2/paths/{PATH}/progress", auth=p.learner, params=params).json()
    assert progress["steps"][0]["latest_finished_attempt_id"] == aid
    print(f"Fixture Mara publication={pub} attempt={aid} transcript={new} turns={len(transcript['turns'])}")


def test_second_assignment_exam_preview_and_replay(path_client):
    p, s = path_client, path_client.stack
    draft, initial_pub = p.publish()
    assert p.call(p.start(0, initial_pub), 3)["review"]["score_percent"] >= 50
    first = p.start(1, initial_pub)
    assert first["patient_name"] == "Leyla Demir"
    first_review = p.call(first, 2)["review"]
    assert first_review["demonstrated_count"] == 2
    data = draft["draft"]
    leyla = data["steps"][1]
    # Select the other patient and voice without changing the explanation/teach-back rubric.
    leyla["character_id"] = data["steps"][0]["character_id"]
    leyla["character_revision"] = data["steps"][0]["character_revision"]
    leyla["difficulty_override"] = "challenging"
    saved = s.c("PUT", p.base + "/draft", auth=p.teacher,
        json={"base_revision": draft["draft_revision"], "draft": data}).json()
    preview = s.c("GET", p.base + "/preview", auth=p.teacher,
                  params={"draft_revision":saved["draft_revision"]}).json()
    private_free(preview)
    assert "objectives" not in preview["steps"][-1]
    _, pub = p.publish()
    assert p.call(p.start(0, pub), 3)["review"]["score_percent"] >= 50
    attempt = p.start(1, pub)
    assert attempt["patient_name"] == preview["steps"][0]["patient_name"]
    actor = s.c("GET", p.base + f"/steps/{STEPS[1]}/assignment", auth=p.teacher,
                params={"draft_revision":saved["draft_revision"]}).json()["actor"]
    assert actor["name"] == attempt["patient_name"] and actor["difficulty"] == "challenging"
    detail = p.call(attempt, 2)
    assert detail["review"]["demonstrated_count"] == 2 and detail["review"]["score_percent"] == 100
    parent = attempt["id"]
    checkpoint = {"moment_id":detail["review"]["moments"][-1]["id"],
                  "expected_revision":detail["review"]["transcript_revision"]}
    def replay(key):
        return s.e("POST", f"/v2/attempts/{parent}/replays", auth=p.learner, expect=(200,201),
                   headers={"Idempotency-Key":str(key)}, json=checkpoint).json()
    key = uuid4()
    child = replay(key)
    assert child["mode"] == "replay" and replay(key)["id"] == child["id"]
    assert replay(uuid4())["id"] != child["id"]
    replayed = p.call(child, 1)
    assert replayed["attempt"]["parent_attempt_id"] == parent
    assert p.detail(parent)["review"] == detail["review"]
    pr = s.e("POST", p.base + f"/steps/{STEPS[1]}/previews", auth=p.teacher, expect=201,
        headers={"Idempotency-Key":str(uuid4())}, json={"draft_revision":saved["draft_revision"]}).json()
    s.e("GET", f"/v2/attempts/{pr['id']}", auth=p.learner, expect=404)
    assert s.e("GET", p.base + f"/steps/{STEPS[1]}/stats", auth=p.teacher,
               params={"publication_id":pub}).json()["attempt_count"] == 1
    exam = p.start(2, pub)
    aid = exam["id"]
    def inspect_active():
        private_free(p.detail(aid))
        private_free(s.e("GET", f"/v2/attempts/{aid}/transcript", auth=p.learner).json())
    assert exam["patient_name"] == "Unknown patient"
    complete = p.call(exam, 3, on_active=inspect_active)
    assert complete["attempt"]["patient_name"] == "Leyla Demir"
    review = complete["review"]
    assert review["score_percent"] == 83 and review["rating"] == "Strong" and review["moments"] == []
    assert "EXAM_PRIVATE" in json.dumps(review["criteria"]) and review["next_step"]
    s.e("GET", f"/v2/attempts/{aid}", auth=p.peer, expect=404)
    s.e("POST", f"/v2/attempts/{aid}/replays", auth=p.learner, expect=(403,409),
        headers={"Idempotency-Key":str(uuid4())}, json=checkpoint)
    print(f"Fixture explanation={parent} replay={child['id']} exam={aid} transcript={review['transcript_revision']}")
