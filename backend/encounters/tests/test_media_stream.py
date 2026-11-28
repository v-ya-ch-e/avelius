import asyncio
import json
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.media_protocol import Audio, MediaFault, Receipt
from app.media_stream import Stream
from app.realtime import available, configure
from app.realtime_fixture import FixturePeer


def test_fixture_stream_only_exposes_heard_words_and_has_no_grader_on_audio_path():
    async def scenario():
        identifier = uuid4()
        binding = SimpleNamespace(attempt_id=identifier, actor_card={"voice": "sage", "opening": "Hello.",
                                  "private": "hidden-marker"}, case_id=UUID(int=1), mode="practice")
        peer = FixturePeer(binding)
        await configure(peer, binding.actor_card, "fixture")
        frames, observations = [], []
        async def emit(frame):
            frames.append(frame)
        stream = Stream(identifier, peer, emit, lambda *event: observations.append(event))
        async def flush():
            while not peer.queue.empty():
                await stream.provider(await peer.receive())

        await flush()
        assert [f["type"] for f in frames] == ["audio", "audio_end"]
        greeting = UUID(frames[-1]["turn_id"])
        await stream.client(Receipt(type="played", turn_id=greeting, samples=480))
        assert frames[-1] == {"type": "caption", "speaker": "patient", "turn_id": str(greeting), "text": "Hello."}
        await stream.client(Audio(type="audio", seq=0, pcm="AAA="))
        await flush()
        first = frames[-1]
        assert first["type"] == "audio_end"
        await stream.client(Receipt(type="played", turn_id=UUID(first["turn_id"]), samples=first["samples"]))
        await stream.client(Audio(type="audio", seq=1, pcm="AAA="))
        await flush()
        expected = [e for e in frames if e["type"] == "audio_end"][-1]
        target = UUID(expected["turn_id"])
        await stream.client(Receipt(type="cutoff", turn_id=target, samples=20))
        await stream.client(Receipt(type="played", turn_id=target, samples=expected["samples"]))
        assert observations[-1][3]["delivery"] == "partial"
        assert observations[-1][3]["text"] == ""
        assert observations[-1][3]["verified_prefix_chars"] == 0
        for value in ["I missed three doses this past week.", "hidden-marker", "session.update"]:
            assert value not in json.dumps([frames, observations])
        with pytest.raises(MediaFault):
            await stream.client(Audio(type="audio", seq=1, pcm="AAA="))
        with pytest.raises(MediaFault):
            await stream.client(Receipt(type="played", turn_id=uuid4(), samples=480))

    asyncio.run(scenario())


def test_pending_generation_can_be_cancelled_before_any_audio_is_sent():
    async def scenario():
        sent, frames = [], []
        class Peer:
            async def send(self, event):
                sent.append(event)
        async def emit(frame):
            frames.append(frame)
        stream = Stream(uuid4(), Peer(), emit, lambda *args: None)
        for index, event in enumerate([
            {"type": "response.created", "response": {"id": "r0"}},
            {"type": "input_audio_buffer.speech_started", "item_id": "s1"},
            {"type": "response.output_item.added", "response_id": "r0", "item": {"id": "p0", "role": "assistant"}},
            {"type": "response.output_audio.delta", "content_index": 0, "item_id": "p0",
             "response_id": "r0", "delta": "AAA="},
        ]):
            await stream.provider({"event_id": f"e{index}", **event})
        assert sent == [{"type": "response.cancel", "response_id": "r0", "event_id":"cancel-r0"}]
        assert frames == []
    asyncio.run(scenario())


def test_live_mode_requires_explicit_time_model_project_and_key(monkeypatch):
    monkeypatch.setenv("AVELIUS_VOICE_MODE", "openai")
    for key in ["OPENAI_REALTIME_API_KEY", "OPENAI_REALTIME_MODEL", "AVELIUS_OPENAI_RETENTION_VERIFIED",
                "AVELIUS_VOICE_MAX_SECONDS"]:
        monkeypatch.delenv(key, raising=False)
    assert not available()
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "fictional")
    monkeypatch.setenv("OPENAI_REALTIME_MODEL", "gpt-realtime")
    monkeypatch.setenv("AVELIUS_OPENAI_RETENTION_VERIFIED", "1")
    assert not available()
    monkeypatch.setenv("AVELIUS_VOICE_MAX_SECONDS", "60")
    assert available()
    monkeypatch.setenv("AVELIUS_VOICE_MAX_SECONDS", "-1")
    assert not available()


def test_next_response_waits_until_upstream_has_trimmed_unheard_context():
    async def run():
        sent = []
        class Peer:
            async def send(self, event):
                sent.append(event)
        async def emit(frame):
            pass
        stream = Stream(uuid4(), Peer(), emit, lambda *_: None)
        async def event(kind, **data):
            await stream.provider({"type": kind, "event_id": str(uuid4()), **data})
        await event("response.created", response={"id":"r"})
        await event("response.output_item.added", response_id="r", item={"id":"p","role":"assistant"})
        await event("response.output_audio.delta", response_id="r", item_id="p", content_index=0, delta="AAA=")
        await event("input_audio_buffer.speech_started", item_id="s")
        await event("input_audio_buffer.committed", item_id="s")
        await event("response.done", response={"id":"r","status":"cancelled"})
        await stream.client(Receipt(type="cutoff", turn_id=stream.items["p"].turn_id, samples=0))
        assert [m["type"] for m in sent] == ["response.cancel", "conversation.item.truncate"]
        await event("error", error={"event_id":"cancel-r","message":"private duplicate cancellation"})
        await event("conversation.item.truncated", item_id="p")
        assert [m["type"] for m in sent][-1] == "response.create"
    asyncio.run(run())
