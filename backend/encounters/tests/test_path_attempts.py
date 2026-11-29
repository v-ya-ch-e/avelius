from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from avelius_contracts import v2
from avelius_contracts.access import SafeError
from avelius_contracts.examples import example_v2
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import attempts_v2 as api, cases_client
from app.db import transaction
from app.main import app
from app.models_v2 import PathAttempt, PathReview
from attempt_helpers import now


def path_token(sub, role="learner", paths=()):
    key = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    stamp = int(now().timestamp())
    payload = {"sub":sub, "role":role, "case_ids":[], "path_ids":list(map(str, paths)), "character_ids":[],
               "iss":"avelius-team", "aud":"avelius-api", "iat":stamp, "exp":stamp+600}
    return {"Authorization": "Bearer " + jwt.encode(payload, key, algorithm="EdDSA")}


def test_voice_budget_limits_a_subject_and_preserves_remaining_global_allowance(monkeypatch):
    from app.models_v2 import PathWorkerState

    monkeypatch.setenv("AVELIUS_VOICE_DAILY_CALLS", "2")
    monkeypatch.setenv("AVELIUS_VOICE_DAILY_CALLS_PER_SUBJECT", "1")
    stamp = now() + timedelta(days=92)
    first, second, third = (str(uuid4()) for _ in range(3))
    try:
        with transaction() as session:
            api._check_capacity(session, first, stamp, consume=False)
            api._check_capacity(session, first, stamp, consume=True)
        with pytest.raises(SafeError) as limit, transaction() as session:
            api._check_capacity(session, first, stamp, consume=False)
        assert (limit.value.status, limit.value.code) == (429, "join_limit")
        with transaction() as session:
            api._check_capacity(session, second, stamp, consume=True)
        with pytest.raises(SafeError) as limit, transaction() as session:
            api._check_capacity(session, third, stamp, consume=True)
        assert (limit.value.status, limit.value.code) == (429, "join_limit")
    finally:
        with transaction() as session:
            session.execute(delete(PathWorkerState).where(PathWorkerState.key.like(f"voice-issuance:{stamp.date()}%")))


@pytest.fixture
def path_call(monkeypatch):
    subject = f"path-{uuid4()}"
    bundle = v2.Bundle.model_validate(example_v2("bundle"))
    published = v2.PublicPath.model_validate(example_v2("path"))
    monkeypatch.setattr(cases_client, "published_path", lambda *_: published)
    def resolve(path_id, step_id, selector):
        if selector.expected_publication_id != bundle.publication_id:
            raise SafeError(409, "version_changed", "Refresh your brief.")
        brief = next((step for step in published.steps if step.step_id == step_id), None)
        if brief is None:
            raise SafeError(404, "not_found", "Resource not found.")
        return bundle.model_copy(update={"step_id": step_id, "brief": brief})
    monkeypatch.setattr(cases_client, "resolve_step", resolve)
    monkeypatch.setenv("AVELIUS_V2_ADMISSIONS", "1")
    monkeypatch.setenv("AVELIUS_VOICE_MODE", "fixture")
    with TestClient(app) as client:
        yield client, subject, bundle
    with transaction() as session:
        session.execute(delete(PathAttempt).where(PathAttempt.owner_sub == subject))


def make_call(fixture):
    client, sub, pin = fixture
    headers = path_token(sub, paths=[pin.path_id]) | {"Idempotency-Key": str(uuid4())}
    body = {"path_id":str(pin.path_id), "step_id":str(pin.step_id), "expected_publication_id":str(pin.publication_id)}
    response = client.post("/v2/attempts", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return headers, body, response.json()["id"]


def test_explicit_unlimited_daily_voice_quota(path_call, monkeypatch):
    client, _, _ = path_call
    headers, _, aid = make_call(path_call)
    endpoint = f"/v2/attempts/{aid}/join"
    monkeypatch.setenv("AVELIUS_VOICE_DAILY_CALLS", "0")
    assert client.post(endpoint, headers=headers).status_code == 429
    monkeypatch.setenv("AVELIUS_VOICE_DAILY_CALLS", "unlimited")
    ticket = client.post(endpoint, headers=headers).json()["ticket"]
    binding = api.redeem(aid, ticket)
    api.mark_lost(aid, binding.epoch)


def test_start_privacy_identity_and_scope(path_call, monkeypatch):
    client, sub, pin = path_call
    headers, body, aid = make_call(path_call)
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: client.post("/v2/attempts", headers=headers, json=body).json(), range(2)))
    assert all(r["id"] == aid and r["publication_id"] == str(pin.publication_id) for r in replies)
    assert not ({"assessment","actor","pin","criteria"} & replies[0].keys())
    assert client.post("/v2/attempts", headers=headers, json=body | {"expected_publication_id": str(uuid4())}).status_code == 409
    assert client.post("/v2/attempts", headers=headers | {"Idempotency-Key": str(uuid4())},
                       json=body | {"expected_publication_id": str(uuid4())}).status_code == 409
    assert client.get(f"/v2/attempts/{aid}", headers=path_token("other", paths=[pin.path_id])).status_code == 404
    assert client.get(f"/v2/attempts/{aid}", headers=path_token(sub)).status_code == 404
    assert client.get(f"/v2/attempts/{aid}", headers=path_token("educator","educator",[pin.path_id])).status_code == 200
    assert client.post(f"/v2/attempts/{aid}/join", headers=path_token("educator","educator",[pin.path_id])).status_code == 404
    monkeypatch.setenv("AVELIUS_V2_ADMISSIONS", "0")
    assert client.post("/v2/attempts", headers=headers, json=body).json()["id"] == aid
    assert client.post(f"/v2/attempts/{aid}/join", headers=headers).status_code == 503
    assert client.post(f"/v2/attempts/{aid}/end", headers=headers, json={"reason":"ended_by_student"}).json()["outcome"] == "failed_to_start"


def test_single_use_admission_intent_ambiguous_open_and_reconnect(path_call, monkeypatch):
    client, sub, pin = path_call
    headers, _, aid = make_call(path_call)
    url = f"/v2/attempts/{aid}"
    def join():
        res = client.post(url + "/join", headers=headers)
        assert res.status_code == 200, res.text
        return res.json()
    response = join()
    assert response == join() and response["media_path"] == url + "/media"
    ticket = response["ticket"]
    def claim(_):
        try:
            return api.redeem(aid, ticket)
        except SafeError as exc:
            assert exc.status == 401
    with ThreadPoolExecutor(2) as pool:
        bindings = [b for b in pool.map(claim, range(2)) if b]
    assert len(bindings) == 1 and bindings[0].actor_card == pin.actor.model_dump(mode="json")
    assert client.post(url+"/join", headers=headers).status_code == 409
    api.mark_open(aid, 1, "test-"+aid)
    api.mark_detached(aid, 1)
    assert client.post(url+"/join", headers=headers).status_code == 409
    monkeypatch.setattr(app.state, "can_resume", lambda key: str(key) == aid)
    ticket2 = join()["ticket"]
    with pytest.raises(SafeError):
        api.redeem(aid, ticket2, lambda key: False)
    second = api.redeem(aid, ticket2, app.state.can_resume)
    assert second.epoch == 2 and second.reconnect
    api.mark_lost(aid, 1)
    assert api.is_open(aid, 2)
    with pytest.raises(SafeError):
        api.mark_open(aid, 2, "other")
    api.mark_open(aid, 2, "test-"+aid)
    finished = client.post(url+"/end", headers=headers, json={"reason":"ended_by_student"}).json()
    assert finished["phase"] == "ended" and finished["closure"] == "closing"
    api.mark_closed(aid, 2, True)
    again = client.post(url+"/end", headers=headers, json={"reason":"interrupted"}).json()
    assert again["ended_at"] == finished["ended_at"] and again["closure"] == "confirmed"


def test_admission_expiry_and_upstream_failure(path_call):
    client, _, _ = path_call
    headers, _, aid = make_call(path_call)
    ticket = client.post(f"/v2/attempts/{aid}/join", headers=headers).json()["ticket"]
    bound = api.redeem(aid, ticket)
    api.mark_lost(aid, bound.epoch)
    with transaction() as session:
        attempt = session.get(PathAttempt, aid)
        assert (attempt.phase, attempt.outcome, attempt.closure) == ("ended", "failed_to_start", "unconfirmed")
        assert attempt.ticket_nonce is None

    owner_headers, _, a2 = make_call(path_call)
    ticket2 = client.post(f"/v2/attempts/{a2}/join", headers=owner_headers).json()["ticket"]
    with transaction() as session:
        session.get(PathAttempt,a2).ticket_expires_at = now() - timedelta(seconds=1)
    with pytest.raises(SafeError):
        api.redeem(a2, ticket2)
    api.expire_calls(now()+timedelta(minutes=2))
    assert client.get(f"/v2/attempts/{a2}", headers=owner_headers).json()["attempt"]["outcome"] == "failed_to_start"


def test_finished_call_releases_learner_slot_but_retains_unconfirmed_global_slot(path_call, monkeypatch):
    client, _, _ = path_call
    monkeypatch.setenv("MAX_SIMULTANEOUS_CALLS", "1")
    headers, _, aid = make_call(path_call)
    ticket = client.post(f"/v2/attempts/{aid}/join", headers=headers).json()["ticket"]
    bound = api.redeem(aid, ticket)
    api.mark_open(aid, bound.epoch, "fixture-parent")
    _, _, child = make_call(path_call)
    join = f"/v2/attempts/{child}/join"
    assert client.post(join, headers=headers).status_code == 429
    client.post(f"/v2/attempts/{aid}/end", headers=headers, json={"reason": "ended_by_student"})
    api.mark_closed(aid, bound.epoch, False)
    monkeypatch.setenv("MAX_GLOBAL_CALLS", "1")
    assert client.post(join, headers=headers).status_code == 429
    monkeypatch.setenv("MAX_GLOBAL_CALLS", "2")
    assert client.post(join, headers=headers).status_code == 200


def test_unconfirmed_binding_ages_out_of_concurrency_cap(path_call, monkeypatch):
    client, _, _ = path_call
    monkeypatch.setenv("MAX_SIMULTANEOUS_CALLS", "1")
    headers, _, aid = make_call(path_call)
    ticket = client.post(f"/v2/attempts/{aid}/join", headers=headers).json()["ticket"]
    binding = api.redeem(aid, ticket)
    api.mark_lost(aid, binding.epoch)
    _, _, second = make_call(path_call)
    url = f"/v2/attempts/{second}/join"
    assert client.post(url, headers=headers).status_code == 429
    with transaction() as session:
        session.get(PathAttempt, aid).binding_intent_at = now() - timedelta(hours=2)
    assert client.post(url, headers=headers).status_code == 200


def test_fixture_media_entry_point_ends_on_same_revision(path_call):
    client, _, _ = path_call
    headers, _, aid = make_call(path_call)
    url = f"/v2/attempts/{aid}"
    admission = client.post(url+"/join", headers=headers).json()
    with client.websocket_connect(admission["media_path"], subprotocols=[admission["transport"]]) as socket:
        socket.send_json({"type":"admit", "ticket":admission["ticket"]})
        assert socket.receive_json() == {"type":"ready", "epoch":1}
        def play():
            captions = []
            while True:
                event = socket.receive_json()
                if event["type"] == "caption":
                    captions.append(event["speaker"])
                elif event["type"] == "audio_end":
                    socket.send_json({"type":"played", "turn_id":event["turn_id"], "samples":event["samples"]})
                    break
                else:
                    assert event["type"] == "audio"
            heard = socket.receive_json()
            assert heard["type"] == "caption" and heard["speaker"] == "patient"
            return captions
        socket.send_json({"type":"audio", "seq":0, "pcm":"AAA="})
        assert play() == ["student"]
        end = client.post(url+"/end", headers=headers, json={"reason":"ended_by_student"})
        assert end.status_code == 200
        assert socket.receive_json() == {"type":"state", "state":"ended"}
    detail = client.get(url, headers=headers).json()["attempt"]
    snapshot = client.get(url+"/transcript", params={"revision":detail["transcript_revision"]}, headers=headers).json()
    assert detail["transcript_status"] == "complete" and detail["outcome"] == "ended_by_student"
    assert snapshot["attempt_id"] == aid and [t["speaker"] for t in snapshot["turns"]] == ["student","patient"]

def test_next_step_requires_passing_current_review(path_call):
    client, sub, pin = path_call
    headers, body, first = make_call(path_call)
    next_step = example_v2("path")["steps"][1]["step_id"]
    def start_next():
        return client.post("/v2/attempts", headers=headers | {"Idempotency-Key": str(uuid4())},
                           json=body | {"step_id": next_step})
    def detail():
        response = client.get(f"/v2/attempts/{first}", headers=headers)
        assert response.status_code == 200
        return response.json()
    assert start_next().json()["error"]["code"] == "step_locked"
    assert detail()["passed"] is None
    with transaction() as session:
        attempt = session.get(PathAttempt, first)
        attempt.phase, attempt.outcome = "ended", "ended_by_student"
        attempt.started_at, attempt.ended_at = now(), now()
        attempt.review_status, attempt.transcript_revision = "available", 1
        content = example_v2("review") | {"score_percent": 49}
        session.add(PathReview(attempt_id=first, revision=1, content=content))
    assert start_next().status_code == 409
    assert detail()["passed"] is False
    with transaction() as session:
        result = session.get(PathReview, (first, 1))
        result.content = result.content | {"score_percent": 50}
    admitted = start_next()
    assert admitted.status_code == 201, admitted.text
    assert detail()["passed"] is True
    with transaction() as session:
        session.get(PathAttempt, first).transcript_revision = 2
    assert start_next().json()["error"]["code"] == "step_locked"
    corrected = detail()
    assert corrected["review"] is None and corrected["passed"] is None
