import asyncio
import json
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.media_protocol import Audio, MediaFault, Receipt
from app.media_stream import Stream
from app.realtime import available, configure
from app.realtime_fixture import FixturePeer


def test_public_transcript_cleans_annotations_without_editing_raw_fragments():
    async def scenario():
        frames, observations = [], []

        async def emit(frame):
            frames.append(frame)

        stream = Stream(uuid4(), None, emit, lambda *event: observations.append(event))
        learner = stream.item("learner", "student")
        learner.text = ". [cli"
        await stream.caption(learner, learner.text)
        learner.text += "ck"
        await stream.caption(learner, learner.text)
        learner.final = True
        await stream.publish(learner, "noise-only")
        assert [frame["text"] for frame in frames] == ["[cli", ""]
        assert not observations

        learner.text = " , Could you explain [background noise] what ‘tired’ means?"
        await stream.caption(learner, learner.text)
        await stream.publish(learner, "spoken", caption=False)
        turn = observations[-1][3]
        assert turn["text"] == frames[-1]["text"] == "Could you explain what ‘tired’ means?"
        assert turn["id"] == frames[-1]["turn_id"] == str(learner.turn_id)
        assert turn["verified_prefix_chars"] == len(turn["text"])
        assert learner.text == " , Could you explain [background noise] what ‘tired’ means?"

        patient = stream.item("patient", "patient")
        patient.text = " .5 was the number I remembered [from the label]."
        assert not patient.public()["text"]
        patient.played = True
        assert patient.public()["text"] == patient.text

    asyncio.run(scenario())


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
        assert frames == []
        await stream.client(Audio(type="audio", seq=0, pcm="AAA="))
        await flush()
        first = frames[-1]
        assert first["type"] == "audio_end"
        await stream.client(Receipt(type="played", turn_id=UUID(first["turn_id"]), samples=first["samples"]))
        assert frames[-1]["speaker"] == "patient" and "shift" in frames[-1]["text"]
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
    assert not available()
    monkeypatch.setenv("OPENAI_REALTIME_MODEL", "gpt-live-1.1")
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
