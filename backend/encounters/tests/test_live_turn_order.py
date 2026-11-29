import asyncio
import base64
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app import live_stream
from app.live import LivePeer
from app.live_stream import LiveStream
from app.media_protocol import Audio, MediaFault, Receipt


@pytest.mark.parametrize("late_audio", ["no", "before_caption", "after_caption"])
def test_short_follow_up_keeps_the_patient_reply_between_learner_turns(late_audio, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(live_stream, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    async def run():
        revisions = {}

        async def emit(_):
            pass

        def observe(_, item_key, version, turn, evidence):
            revisions[item_key] = turn

        peer = SimpleNamespace(failed=False, reader=SimpleNamespace(done=lambda: False),
                               offer_pending_delegation=lambda *_: False)
        stream = LiveStream(uuid4(), peer, emit, observe)

        async def fragment(speaker, key, start, end, words):
            await stream.provider({"type": f"session.{speaker}_transcript.delta", "event_id": key,
                                   "start_ms": start, "end_ms": end, "delta": words})

        async def audio(start, end, audible):
            sample = b"\x00\x10" if audible else b"\x00\x00"
            await stream.provider({"type": "session.output_audio.delta", "start_ms": start, "end_ms": end,
                                   "delta": base64.b64encode(sample * (24 * (end - start))).decode()})

        await fragment("input", "question", 100, 420, "How are you?")
        first_turn = stream.student.turn_id
        if late_audio != "no":
            await fragment("input", "followup", 1030, 1220, "Since")
        if late_audio == "after_caption":
            clock[0] = 1.5
            await stream.check_cutoffs()
            assert revisions[stream.student.key]["text"] == "How are you? Since"
        await audio(540, 920, True)
        await fragment("output", "reply", 540, 920, "A bit tired.")
        await stream.finish_audio()
        await stream.client(Receipt(type="played", turn_id=stream.output.turn_id, samples=stream.output.sent))
        await audio(920, 1400, False)
        if late_audio == "no":
            await fragment("input", "followup", 1030, 1220, "Since")
        await fragment("input", "followup-ending", 1230, 1360, " when?")
        await fragment("input", "followup-ending", 1230, 1360, " when?")
        await stream.finalize_learner()

        turns = sorted(revisions.values(), key=lambda turn: turn["start_ms"])
        assert [(t["speaker"], t["text"]) for t in turns] == [
            ("student", "How are you?"), ("patient", "A bit tired."), ("student", "Since when?")]
        assert turns[0]["id"] == str(first_turn)
        assert len({t["id"] for t in turns}) == 3

    asyncio.run(run())


def test_learner_fragment_is_preserved_if_provider_close_fails():
    async def run():
        captured = []

        async def emit(_):
            pass

        async def request_close():
            raise MediaFault("Provider connection closed")

        stream = LiveStream(uuid4(), SimpleNamespace(request_close=request_close), emit,
                            lambda _, _item, _version, turn, _proof: captured.append(turn))
        first = {"type": "session.input_transcript.delta", "event_id": "one",
                 "start_ms": 100, "end_ms": 420, "delta": "What happened?"}
        await stream.provider(first)
        await stream.provider({**first, "event_id": "two", "start_ms": 500,
                               "end_ms": 720, "delta": " Then what?"})
        assert captured == []
        await stream.settle()
        assert [t["text"] for t in captured] == ["What happened? Then what?"]

    asyncio.run(run())


def test_learner_question_survives_long_clause_pauses_and_repeated_words(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(live_stream, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    async def run():
        captions, captured = [], []

        async def emit(frame):
            captions.append(frame)

        peer = SimpleNamespace(failed=False, reader=SimpleNamespace(done=lambda: False),
                               offer_pending_delegation=lambda *_: False)
        stream = LiveStream(uuid4(), peer, emit, lambda _, _item, version, turn, _proof: captured.append((version, turn)))

        async def fragment(key, start, end, words):
            await stream.provider({"type": "session.input_transcript.delta", "event_id": key,
                                   "start_ms": start, "end_ms": end, "delta": words})

        await fragment("first", 45000, 46500, "Can we make an appointment for some blood")
        assert [frame["text"] for frame in captions] == ["Can we make an appointment for some blood"]
        assert captured == []
        clock[0] = 0.4
        await stream.check_cutoffs()
        assert captured == []
        clock[0] = 1.2
        await stream.check_cutoffs()
        assert len(captured) == 1

        clock[0] = 2.0
        await fragment("continued", 50000, 52000, "tests to understand a little")
        clock[0] = 2.7
        await stream.check_cutoffs()
        assert len(captured) == 1
        assert captions[-1]["text"].endswith("blood tests to understand a little")
        await fragment("repeat", 55000, 55300, "a little more?")
        await fragment("repeat", 55000, 55300, "a little more?")
        clock[0] = 3.9
        await stream.check_cutoffs()
        assert [version for version, _ in captured] == [1, 2]
        assert captured[-1][1]["text"] == "Can we make an appointment for some blood tests to understand a little a little more?"
        assert captured[-1][1]["finality"] == "final"
        assert len({frame["turn_id"] for frame in captions}) == 1
        assert {frame["start_ms"] for frame in captions} == {45000}

        await fragment("new", 64000, 64500, "What do you think?")
        assert captions[-1]["turn_id"] != captions[0]["turn_id"]

    asyncio.run(run())


def test_hold_recovery_waits_for_playout_and_quiet_even_without_live_marks(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(live_stream, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    async def run():
        cues = []

        async def ignore(_):
            pass

        peer = SimpleNamespace(failed=False, reader=SimpleNamespace(done=lambda: False), send=ignore,
                               offer_conversation_repair=lambda key, text: cues.append((key, text)),
                               offer_pending_delegation=lambda *_: False)
        stream = LiveStream(uuid4(), peer, ignore, lambda *_: None)
        await stream.provider({"type": "session.input_transcript.delta", "event_id": "question",
                               "start_ms": 100, "end_ms": 600, "delta": "What do you think?"})
        clock[0] = 1.0
        voice = base64.b64encode(b"\x00\x10" * 2400).decode()
        await stream.provider({"type": "session.output_audio.delta", "start_ms": 1000, "end_ms": 1100,
                               "delta": voice})
        await stream.provider({"type": "session.output_transcript.delta", "event_id": "hold",
                               "start_ms": 1000, "end_ms": 1100, "delta": "Just thinking."})
        item = stream.output
        await stream.finish_audio()

        clock[0] = 1.5
        await stream.client(Receipt(type="played", turn_id=item.turn_id, samples=item.sent))
        await stream.check_cutoffs()
        assert cues == []
        clock[0] = 2.1
        await stream.check_cutoffs()
        assert cues == [(f"conversation-{item.turn_id}", "Just thinking.")]

        clock[0] = 2.2
        await stream.microphone(Audio(type="audio", seq=0, pcm=voice))
        await stream.check_cutoffs()
        assert len(cues) == 1
        assert stream.last_learner_speech == 2.2
        silence = base64.b64encode(bytes(4800)).decode()
        await stream.microphone(Audio(type="audio", seq=1, pcm=silence))
        await stream.provider({"type": "session.input_transcript.delta", "event_id": "followup",
                               "start_ms": 2220, "end_ms": 2700, "delta": "I mean about making a visit."})
        clock[0] = 3.8
        await stream.check_cutoffs()
        assert len(cues) == 1

    asyncio.run(run())


@pytest.mark.parametrize("has_queued_output", [False, True])
def test_stream_resolves_provider_delegation_after_learner_and_playout_are_quiet(has_queued_output, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(live_stream, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    async def run():
        commands = []

        async def send(event):
            commands.append(event)

        async def ignore(_):
            pass

        def commentary():
            return [cmd for cmd in commands if cmd["type"] == "session.commentary.append"]

        peer = LivePeer(SimpleNamespace(send=send), None, None)
        peer.reader = SimpleNamespace(done=lambda: False)
        stream = LiveStream(uuid4(), peer, ignore, lambda *_: None)
        peer.record_delegation({"type": "session.delegation.created", "event_id": "evt_1", "offset_ms": 700,
                                "delegation": {"id": "hold_1", "type": "delegation", "target": "client"}})
        await peer.delegation_writer
        await stream.check_cutoffs()
        assert not commentary()
        await stream.provider({"type": "session.input_transcript.delta", "event_id": "question",
                               "start_ms": 100, "end_ms": 600, "delta": "What do you think?"})
        await stream.check_cutoffs()
        assert not commentary()

        voice = base64.b64encode(b"\x00\x10" * 2400).decode()
        if has_queued_output:
            clock[0] = 0.5
            await stream.provider({"type": "session.output_audio.delta", "start_ms": 1000, "end_ms": 1100,
                                   "delta": voice})
            await stream.provider({"type": "session.output_transcript.delta", "event_id": "filler",
                                   "start_ms": 1000, "end_ms": 1100, "delta": "Just thinking."})
            clock[0] = 1.4
            await stream.check_cutoffs()
            assert not commentary()
            item = stream.output
            await stream.client(Receipt(type="played", turn_id=item.turn_id, samples=item.sent))

        clock[0] = 1.5
        await stream.microphone(Audio(type="audio", seq=0, pcm=voice))
        await stream.check_cutoffs()
        assert not commentary()
        await stream.microphone(Audio(type="audio", seq=1, pcm=base64.b64encode(bytes(4800)).decode()))

        clock[0] = 2.6
        await stream.check_cutoffs()
        await peer.delegation_writer
        assert [(cmd["event_id"], cmd["delegation_id"]) for cmd in commentary()] == [("resolve-hold_1", "hold_1")]
        assert peer.pending_delegation() is None
        clock[0] = 3.0
        await stream.check_cutoffs()
        assert peer.repair_event is None

    asyncio.run(run())
