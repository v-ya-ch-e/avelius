import time
from threading import Event
from uuid import UUID, uuid4, uuid5

import pytest
from avelius_contracts import v2
from avelius_contracts.access import install
from avelius_contracts.examples import example_v2
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete
from starlette.websockets import WebSocketDisconnect

from app import attempts_v2, cases_client, media, stream_evidence
from app.db import transaction
from app.media_protocol import PROTOCOL
from app.models_v2 import PathAttempt, StreamItem
from test_path_attempts import path_token


@pytest.fixture
def call(monkeypatch):
    pin = v2.Bundle.model_validate(example_v2("bundle"))
    published = v2.PublicPath.model_validate(example_v2("path"))
    monkeypatch.setattr(cases_client, "published_path", lambda *_: published)
    monkeypatch.setattr(cases_client, "resolve_step", lambda *_: pin)
    monkeypatch.setenv("AVELIUS_V2_ADMISSIONS", "1")
    monkeypatch.setenv("AVELIUS_VOICE_MODE", "fixture")
    app = FastAPI()
    install(app)
    for router in [attempts_v2.router, media.router, stream_evidence.router]:
        app.include_router(router)
    app.state.can_resume = media.can_resume
    app.state.resume_pending = media.resume_pending
    owner = f"media-{uuid4()}"
    headers = path_token(owner, paths=[pin.path_id]) | {"Idempotency-Key": str(uuid4())}
    with TestClient(app) as client:
        res = client.post("/v2/attempts", headers=headers, json={
            "path_id": str(pin.path_id), "step_id": str(pin.step_id), "expected_publication_id": str(pin.publication_id)})
        assert res.status_code == 201
        aid = UUID(res.json()["id"])
        try:
            yield client, headers, aid, pin
        finally:
            client.post(f"/v2/attempts/{aid}/end", headers=headers, json={"reason": "ended_by_student"})
            client.portal.call(media.drain)
    with transaction() as session:
        session.execute(delete(PathAttempt).where(PathAttempt.owner_sub == owner))


def test_websocket_one_ticket_safe_playout_cutoff_and_late_correction(call):
    client, headers, aid, pin = call
    url = f"/v2/attempts/{aid}"
    admission = client.post(url + "/join", headers=headers).json()
    address = admission["media_path"]
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(address, subprotocols=[PROTOCOL],
                                                                     headers={"origin": "https://other.invalid"}):
        pass
    with client.websocket_connect(address, subprotocols=[PROTOCOL]) as ws:
        ws.send_json({"type": "session.update", "instructions": "bad"})
        assert ws.receive()["type"] == "websocket.close"
    with client.websocket_connect(address, subprotocols=[PROTOCOL]) as ws:
        ws.send_json({"type": "admit", "ticket": admission["ticket"]})
        assert ws.receive_json() == {"type": "ready", "epoch": 1}
        with client.websocket_connect(address, subprotocols=[PROTOCOL]) as wrong:
            wrong.send_json({"type": "admit", "ticket": admission["ticket"]})
            assert wrong.receive()["type"] == "websocket.close"
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"
        ws.send_json({"type": "audio", "seq": 0, "pcm": "AAA="})
        assert ws.receive_json()["speaker"] == "student"
        assert ws.receive_json()["type"] == "audio"
        final = ws.receive_json()
        assert final["type"] == "audio_end"
        ws.send_json({"type": "played", "turn_id": final["turn_id"], "samples": final["samples"]})
        assert ws.receive_json()["type"] == "caption"
        ws.send_json({"type": "audio", "seq": 1, "pcm": "AAA="})
        student = ws.receive_json()
        assert student["speaker"] == "student" and "how many doses" in student["text"]
        assert ws.receive_json()["type"] == "audio"
        final = ws.receive_json()
        assert final["type"] == "audio_end"
        receipt = {"type": "cutoff", "samples": 0, "turn_id": final["turn_id"]}
        ws.send_json(receipt)
        ws.send_json(receipt)
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
        assert client.post(url + "/end", headers=headers, json={"reason": "ended_by_student"}).is_success
        assert ws.receive_json() == {"type": "state", "state": "ended"}
    original = client.get(url + "/transcript", headers=headers).json()
    assert [(t["speaker"], t["delivery"]) for t in original["turns"]] == [
        ("student", "captured"), ("patient", "played"), ("student", "captured"), ("patient", "partial")]
    cut = original["turns"][-1]
    assert cut["interrupted"] and cut["text"] == "" and cut["verified_prefix_chars"] == 0
    with transaction() as session:
        attempt = session.get(PathAttempt, aid)
        provider = attempt.provider_id
        state = session.get(StreamItem, (aid, "p_1")).state
        assert state["evidence"]["generation_completed"] and state["evidence"]["played_samples"] == 480
    corrected = "Walk me through a normal working week."
    assert stream_evidence.correct_student(aid, provider, "s_1", 99, "correction-1", corrected)
    assert not stream_evidence.correct_student(aid, provider, "s_1", 98, "stale", "obsolete")
    assert not stream_evidence.correct_student(aid, provider, "s_1", 99, "correction-1", corrected)
    assert not stream_evidence.correct_student(aid, provider, "p_1", 99, "wrong-speaker", corrected)
    new = client.get(url + "/transcript", headers=headers).json()
    assert new["revision"] == original["revision"] + 1
    assert new["turns"][0]["id"] == str(uuid5(aid, "s_1"))
    assert new["turns"][0]["text"] == corrected
    assert client.get(url + "/transcript", params={"revision": original["revision"]}, headers=headers).json() == original
    assert client.get(url + "/transcript", headers=path_token("another", paths=[pin.path_id])).status_code == 404


@pytest.mark.parametrize("finish_during_attach", [False, True])
def test_resume_only_original_peer_with_new_epoch(call, monkeypatch, finish_during_attach):
    client, headers, aid, _ = call
    url = f"/v2/attempts/{aid}"
    detaching = Event()
    allow_detach = Event()
    redeemed = Event()
    watchdog_checked = Event()
    allow_attach = Event()
    mark_detached = attempts_v2.mark_detached
    redeem_ticket = attempts_v2.redeem
    is_open = attempts_v2.is_open

    def delay_detach(attempt_id, epoch):
        detaching.set()
        assert allow_detach.wait(5)
        return mark_detached(attempt_id, epoch)

    def delay_attach(attempt_id, ticket, can_resume):
        binding = redeem_ticket(attempt_id, ticket, can_resume)
        if binding.reconnect:
            redeemed.set()
            assert allow_attach.wait(5)
        return binding

    def check_open(attempt_id, provider_id):
        check_handoff = redeemed.is_set() and not watchdog_checked.is_set()
        opened = is_open(attempt_id, provider_id)
        if check_handoff:
            assert opened
            watchdog_checked.set()
        return opened

    monkeypatch.setattr(attempts_v2, "mark_detached", delay_detach)
    monkeypatch.setattr(attempts_v2, "redeem", delay_attach)
    monkeypatch.setattr(attempts_v2, "is_open", check_open)
    join = client.post(url + "/join", headers=headers).json()
    with client.websocket_connect(join["media_path"], subprotocols=[PROTOCOL]) as ws:
        ws.send_json({"type": "admit", "ticket": join["ticket"]})
        assert ws.receive_json()["epoch"] == 1
        ws.send_json({"type":"audio", "seq":0, "pcm":"AAA="})
        assert ws.receive_json()["speaker"] == "student"
        ws.receive_json()
        assert ws.receive_json()["type"] == "audio_end"
        with transaction() as session:
            original = session.get(PathAttempt, aid).provider_id
        ws.close()
        try:
            assert detaching.wait(3)
            early = client.post(url + "/join", headers=headers)
            assert early.status_code == 409 and early.json()["error"]["code"] == "resume_pending"
        finally:
            allow_detach.set()
        deadline = time.monotonic() + 3
        while not media.can_resume(aid) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert media.can_resume(aid)
    again = client.post(url + "/join", headers=headers)
    assert again.status_code == 200, again.text
    with client.websocket_connect(join["media_path"], subprotocols=[PROTOCOL]) as ws:
        ws.send_json({"type": "admit", "ticket": again.json()["ticket"]})
        try:
            assert watchdog_checked.wait(3)
            if finish_during_attach:
                ended = client.post(url + "/end", headers=headers, json={"reason": "ended_by_student"})
                assert ended.raise_for_status().json()["outcome"] == "ended_by_student"
                deadline = time.monotonic() + 2
                while aid in media._calls and time.monotonic() < deadline:
                    time.sleep(0.02)
                detail = client.get(url, headers=headers).raise_for_status().json()["attempt"]
                assert detail["closure"] == "confirmed"
        finally:
            allow_attach.set()
        if finish_during_attach:
            assert ws.receive()["type"] == "websocket.close"
            return
        assert ws.receive_json() == {"type": "ready", "epoch": 2}
        with transaction() as session:
            attempt = session.get(PathAttempt, aid)
            assert attempt.provider_id == original and attempt.media_epoch == 2
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
        client.post(url + "/end", headers=headers, json={"reason": "ended_by_student"})
        assert ws.receive_json()["state"] == "ended"


@pytest.mark.parametrize("loss", ["idle", "write_timeout"])
def test_transport_loss_keeps_original_call_reconnectable(call, monkeypatch, loss):
    client, headers, aid, _ = call
    url = f"/v2/attempts/{aid}"
    monkeypatch.setattr(media, "IDLE_TIMEOUT", 0.5)
    send = media.send
    write_failed = Event()

    async def send_with_loss(socket, frame):
        if frame["type"] == "audio" and not write_failed.is_set():
            write_failed.set()
            raise TimeoutError
        await send(socket, frame)

    if loss == "write_timeout":
        monkeypatch.setattr(media, "send", send_with_loss)

    join = client.post(url + "/join", headers=headers).raise_for_status().json()
    with client.websocket_connect(join["media_path"], subprotocols=[PROTOCOL]) as ws:
        ws.send_json({"type": "admit", "ticket": join["ticket"]})
        assert ws.receive_json()["epoch"] == 1
        original_peer = media._calls[aid].peer
        if loss == "write_timeout":
            ws.send_json({"type": "audio", "seq": 0, "pcm": "AAA="})
            assert ws.receive_json()["speaker"] == "student"
            assert write_failed.wait(2)
        assert ws.receive() == {"type": "websocket.close", "code": 1001, "reason": ""}

    again = client.post(url + "/join", headers=headers).raise_for_status().json()
    with client.websocket_connect(again["media_path"], subprotocols=[PROTOCOL]) as ws:
        ws.send_json({"type": "admit", "ticket": again["ticket"]})
        assert ws.receive_json() == {"type": "ready", "epoch": 2}
        assert media._calls[aid].peer is original_peer
        ws.send_json({"type": "audio", "seq": 0, "pcm": "AAA="})
        assert ws.receive_json()["speaker"] == "student"
        assert ws.receive_json()["type"] == "audio"
        final = ws.receive_json()
        ws.send_json({"type": "played", "samples": final["samples"], "turn_id": final["turn_id"]})
        assert ws.receive_json()["speaker"] == "patient"
        client.post(url + "/end", headers=headers, json={"reason": "ended_by_student"}).raise_for_status()
        assert ws.receive_json() == {"type": "state", "state": "ended"}

    turns = client.get(url + "/transcript", headers=headers).raise_for_status().json()["turns"]
    assert [t["speaker"] for t in turns if t["text"]] == (
        ["student", "student", "patient"] if loss == "write_timeout" else ["student", "patient"])


def test_disclosures_are_distinct_from_learner_actions_and_uncertain_audio():
    from app.assessment import assessable_turns
    from app.assessment_fixture import fixture_disclosures

    pin = example_v2("bundle")
    action = {"id": "a", "speaker": "student", "text": "Tell me everything.", "delivery": "captured", "start_ms": 1}
    patient = {"id": "b", "speaker": "patient", "text": "I missed three doses this past week.", "delivery": "played",
               "start_ms": 2}
    def classify(turns):
        eligible = assessable_turns([dict(turn, finality="final", verified_prefix_chars=len(turn["text"])) for turn in turns])
        return fixture_disclosures(pin["actor"]["facts"], eligible)
    assert classify([action, patient])[0]["state"] == "early"
    assert classify([patient])[0]["trigger_turn_id"] is None
    direct = {**action, "text":"When you say usually, how many doses did you miss in the past seven days?"}
    assert classify([direct, patient])[0]["state"] == "permitted"
    assert classify([direct, patient | {"delivery": "partial", "text": ""}]) == []


def test_upstream_loss_settles_same_active_attempt(call, monkeypatch):
    from app.realtime_fixture import FixturePeer
    from app.media_protocol import MediaFault
    original = FixturePeer.receive
    async def lose_after_configuration(self):
        event = await original(self)
        if event["type"] == "input_audio_buffer.speech_started":
            raise MediaFault("Voice connection interrupted")
        return event
    monkeypatch.setattr(FixturePeer, "receive", lose_after_configuration)
    client, headers, aid, _ = call
    url = f"/v2/attempts/{aid}"
    join = client.post(url + "/join", headers=headers).json()
    with client.websocket_connect(join["media_path"], subprotocols=[PROTOCOL]) as ws:
        ws.send_json({"type": "admit", "ticket": join["ticket"]})
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type":"audio", "seq":0, "pcm":"AAA="})
        assert ws.receive_json() == {"type": "state", "state": "interrupted"}
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        row = client.get(url, headers=headers).json()["attempt"]
        if row["phase"] == "ended":
            break
        time.sleep(0.01)
    assert row["id"] == str(aid) and row["outcome"] == "interrupted"
    assert row["transcript_status"] == "unavailable"


def test_out_of_order_learner_final_keeps_turn_position_and_private_sample_proof(call):
    client, headers, aid, _ = call
    url = f"/v2/attempts/{aid}"
    ticket = client.post(url + "/join", headers=headers).json()["ticket"]
    binding = attempts_v2.redeem(aid, ticket)
    attempts_v2.mark_open(aid, binding.epoch, "fixture-record")
    def update(item, order, version, speaker, text="", proof=None):
        turn = dict(id=str(uuid5(aid,item)), speaker=speaker, start_ms=order, end_ms=None, text=text,
                    delivery="captured" if speaker=="student" else "played",
                    finality="final" if text else "provisional", interrupted=False, verified_prefix_chars=len(text))
        return stream_evidence.record(aid, "fixture-record", 1, f"event-{item}-{version}", item, version, turn, proof)
    assert update("s", 1, 1, "student")
    from app.media_protocol import MediaFault
    with pytest.raises(MediaFault, match="playout"):
        update("p", 2, 1, "patient", "Heard response.")
    proof = {"sent_samples": 480, "played_samples": 480, "generation_completed": True, "response_id": "r"}
    assert update("p", 2, 1, "patient", "Heard response.", proof)
    assert update("s", 1, 2, "student", "Late learner final.")
    assert not update("s", 1, 1, "student")
    received = client.get(url + "/transcript", headers=headers).json()["turns"]
    assert [t["text"] for t in received] == ["Late learner final.", "Heard response."]
    assert all("response_id" not in t for t in received)
