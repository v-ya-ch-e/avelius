import asyncio
import time
from threading import Event
from uuid import UUID, uuid4

import pytest
from avelius_contracts.examples import example_v2
from sqlalchemy.exc import SQLAlchemyError

from app import attempts_v2, media
from app.db import transaction
from app.media_protocol import MediaFault, PROTOCOL
from app.media_stream import Stream
from app.models_v2 import PathAttempt
from app.realtime_fixture import FixturePeer
from test_path_attempts import make_call, path_call, path_token


def test_interrupted_exam_is_terminal_while_provider_is_closing(path_call, monkeypatch):
    client, owner, bundle = path_call
    pin = bundle.model_dump(mode="json")
    brief = dict(example_v2("exam_brief"), patient_name=pin["actor"]["name"])
    exam_id = uuid4()
    pin.update(brief=brief, step_id=brief["step_id"])
    with transaction() as session:
        session.add(PathAttempt(id=exam_id, owner_sub=owner, start_key=uuid4(), mode="exam", pin=pin,
                                path_id=bundle.path_id, publication_id=bundle.publication_id,
                                step_id=UUID(brief["step_id"]), draft_revision=bundle.draft_revision))

    close_started = Event()
    release_close = Event()
    original_call = media.new_call
    original_receive = FixturePeer.receive

    async def hold_close():
        close_started.set()
        await asyncio.to_thread(release_close.wait, 3)

    async def connect(binding):
        call = await original_call(binding)
        call.stack.push_async_callback(hold_close)
        return call

    async def receive(self):
        event = await original_receive(self)
        if event["type"] == "input_audio_buffer.speech_started":
            raise MediaFault("Voice connection interrupted")
        return event

    monkeypatch.setattr(media, "new_call", connect)
    monkeypatch.setattr(FixturePeer, "receive", receive)
    headers = path_token(owner, paths=[bundle.path_id])
    url = f"/v2/attempts/{exam_id}"
    join = client.post(url + "/join", headers=headers).raise_for_status().json()
    with client.websocket_connect(join["media_path"], subprotocols=[PROTOCOL]) as socket:
        socket.send_json({"type": "admit", "ticket": join["ticket"]})
        assert socket.receive_json()["type"] == "ready"
        socket.send_json({"type": "audio", "seq": 0, "pcm": "AAA="})
        try:
            assert socket.receive_json() == {"type": "state", "state": "interrupted"}
            assert close_started.wait(2)
            detail = client.get(url, headers=headers).raise_for_status().json()
            assert detail["attempt"]["phase"] == "ended"
            assert detail["attempt"]["outcome"] == "interrupted"
            assert detail["attempt"]["closure"] == "closing"
            assert detail["attempt"]["review_reason"] == "exam_incomplete"
            assert detail["review"] is None
        finally:
            release_close.set()


@pytest.mark.parametrize("failure", ["playout", "storage"])
def test_failed_detach_settles_attempt_and_releases_peer(path_call, monkeypatch, failure):
    client, _, _ = path_call
    headers, _, attempt_id = make_call(path_call)
    url = f"/v2/attempts/{attempt_id}"

    async def stop_pending(self, *, detach=False):
        assert detach
        raise TimeoutError

    def mark_detached(attempt_id, epoch):
        raise SQLAlchemyError

    if failure == "playout":
        monkeypatch.setattr(Stream, "stop_pending", stop_pending)
    else:
        monkeypatch.setattr(attempts_v2, "mark_detached", mark_detached)
    join = client.post(url + "/join", headers=headers).raise_for_status().json()
    with client.websocket_connect(join["media_path"], subprotocols=[PROTOCOL]) as socket:
        socket.send_json({"type": "admit", "ticket": join["ticket"]})
        assert socket.receive_json()["type"] == "ready"
        socket.close()
        deadline = time.monotonic() + 2
        while True:
            detail = client.get(url, headers=headers).raise_for_status().json()["attempt"]
            if detail["closure"] == "confirmed" or time.monotonic() >= deadline:
                break
            time.sleep(0.02)
        assert detail["phase"] == "ended" and detail["outcome"] == "interrupted"
        assert detail["closure"] == "confirmed"
        assert client.post(url + "/join", headers=headers).json()["error"]["code"] == "call_ended"
