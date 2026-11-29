import asyncio
import base64
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from websockets.asyncio.server import serve

from app import live, realtime
from app.live_stream import LiveStream
from app.media_protocol import Audio, MediaFault, Receipt
from app.practice_wrapup import PracticeWrapUp, is_clear_farewell


@pytest.mark.parametrize("command_error,replay", [(False, False), (True, True)])
def test_one_live_session_private_card_replay_and_remote_close(monkeypatch, command_error, replay):
    async def scenario():
        requests, received = [], []
        close_event = asyncio.Event()

        async def handler(ws):
            requests.append(ws.request.path)
            if ws.request.path.endswith("/attach"):
                await close_event.wait()
                return
            start = json.loads(await ws.recv())
            received.append(start)
            session = {**start["session"], "id": "live_test"}
            await ws.send(json.dumps({"type": "session.started", "session": session}))
            assert json.loads(await ws.recv())["type"] == "session.close"
            if command_error:
                await ws.send(json.dumps({"type": "error", "error": {"code": "invalid_request_error"}}))
            await ws.send(json.dumps({"type": "session.closed", "session": session}))
            close_event.set()

        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            monkeypatch.setattr(live, "URL", f"ws://127.0.0.1:{port}/v1/live/sessions")
            monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "fictional")
            async with live.open_live(SimpleNamespace(attempt_id=uuid4())) as peer:
                history = [dict(speaker="student", text="How has your morning been?"),
                           dict(speaker="patient", text="Usually.")]
                assert await peer.configure({"voice": "coral", "name": "private-marker"}, history if replay else [], replay) == "live_test"
            assert peer.confirmed
        assert requests == ["/v1/live/sessions", "/v1/live/sessions/live_test/attach"]
        assert len(received) == 1 and json.dumps(received).count("private-marker") == 1
        config = received[0]["session"]
        assert config["store"] is False and config["delegation"] == {"type": "client"}
        assert config["model"] == "gpt-live-1.1" and "Wait silently for the caller to speak first" in config["instructions"]
        assert [(item["role"], item["content"][0]["type"]) for item in config["input"]] == ([
            ("user", "input_text"), ("assistant", "output_text")] if replay else [])

    asyncio.run(scenario())


def test_cutoff_context_can_stall_or_be_rejected_without_stopping_audio():
    async def scenario():
        primary, reflected = asyncio.Queue(), asyncio.Queue()
        writing, release = asyncio.Event(), asyncio.Event()
        mic = []

        async def send(frame):
            if frame["type"] == "session.thinking.append":
                writing.set()
                await release.wait()
            else:
                mic.append(frame)

        peer = live.LivePeer(SimpleNamespace(send=send, receive=primary.get), None, None)
        peer.session_id = "test"
        peer.reflected = SimpleNamespace(receive=reflected.get)
        peer.reader = asyncio.create_task(peer.monitor())
        try:
            await peer.send({"type": "session.thinking.append", "delegation_id": None, "event_id": "cutoff-one",
                             "content": "The previous reply was interrupted."})
            await asyncio.wait_for(writing.wait(), 1)
            frame = {"type": "session.input_audio.append", "audio": "AAA="}
            await asyncio.wait_for(peer.send(frame), 1)
            assert mic == [frame]
            release.set()
            rejection = {"type": "error", "error": {"client_event_id": "cutoff-one", "code": "invalid_request_error"}}
            await primary.put(rejection)
            await reflected.put(rejection)
            audio = {"type": "session.output_audio.delta", "start_ms": 0, "end_ms": 20,
                     "delta": base64.b64encode(b"\x00\x10" * 480).decode()}
            await reflected.put(audio)
            await asyncio.sleep(0)
            assert not peer.failed and await peer.receive() == audio
            await primary.put({"type": "error", "error": {"client_event_id": "other"}})
            await primary.put({"type": "session.closed", "session": {"id": "test"}})
            await asyncio.wait_for(peer.reader, 1)
            assert peer.failed and peer.confirmed
        finally:
            release.set()
            peer.reader.cancel()
            await asyncio.gather(peer.reader, return_exceptions=True)
            await peer.finish()

    asyncio.run(scenario())


def test_reflected_terminal_must_identify_the_bound_session():
    peer = live.LivePeer(None, None, None)
    peer.session_id = "bound"
    assert not peer.terminal({"type": "session.updated", "session": {"id": "bound"}})
    for session in (None, {}, {"id": "other"}):
        assert peer.terminal({"type": "session.closed", "session": session})
        assert not peer.confirmed
    assert peer.terminal({"type": "session.closed", "session": {"id": "bound"}})
    assert peer.confirmed


def test_practice_farewell_needs_audible_goodbye_and_time_to_respond():
    peer = live.LivePeer(None, None, None)
    peer.farewell_event = "farewell"
    item = SimpleNamespace(start_ms=200, turn_id=uuid4(), played=False, stopped=False,
                           text="Thank you. Goodbye.")
    stream = SimpleNamespace(peer=peer, output=item, last_learner_speech=1.0, student=None)
    wrapup = PracticeWrapUp(2.0, 180)
    assert wrapup.confirmed(stream, 3.0) is None
    ack = {"type": "session.instructions.appended", "client_event_id": "farewell", "start_ms": 190, "end_ms": 250}
    for invalid in ({"type": "session.commentary.appended"}, {"client_event_id": "other"}, {"start_ms": 260},
                    {"start_ms": False}, {"end_ms": 3_600_001}, {"start_ms": -1}):
        peer.record_farewell_ack({**ack, **invalid})
        assert peer.farewell_context_start is None
    peer.record_farewell_ack(ack)
    assert wrapup.confirmed(stream, 4.0) is None
    item.played = True
    item.text = "What should I do before I say goodbye?"
    assert wrapup.confirmed(stream, 5.0) is None
    item.text = ". Thank you, goodbye. [click"
    assert wrapup.confirmed(stream, 6.0) is None
    assert wrapup.confirmed(stream, 7.0) is None
    stream.last_learner_speech = 7.0
    stream.student = SimpleNamespace(start_ms=240, text="What else should I know?")
    assert wrapup.confirmed(stream, 8.1) is None
    stream.student.text = "Thanks, goodbye! [noise]"
    assert wrapup.confirmed(stream, 8.1) == (item.turn_id, "Thank you, goodbye.")
    item.stopped = True
    assert wrapup.confirmed(stream, 9.0) is None


def test_instruction_ack_requires_new_played_pcm_and_a_reply_window():
    async def scenario():
        public = []

        async def emit(frame):
            public.append(frame)

        peer = live.LivePeer(None, None, None)
        peer.farewell_event = "farewell"
        stream = LiveStream(uuid4(), peer, emit, lambda *_: None)
        await stream.provider({"type": "session.input_transcript.delta", "event_id": "learner",
                               "start_ms": 100, "end_ms": 600, "delta": "Thank you for calling."})
        wrapup = PracticeWrapUp(10.0, 980)
        peer.record_farewell_ack({"type": "session.instructions.appended", "client_event_id": "farewell",
                                  "start_ms": 950, "end_ms": 1050})
        assert peer.farewell_context_start == 950
        assert wrapup.confirmed(stream, 12.5) is None and not peer.confirmed
        assert not any(frame["type"] == "audio" for frame in public)

        async def farewell(start, key):
            await stream.provider({"type": "session.output_audio.delta", "start_ms": start, "end_ms": start + 20,
                                   "delta": base64.b64encode(b"\x00\x10" * 480).decode()})
            await stream.provider({"type": "session.output_transcript.delta", "event_id": key,
                                   "start_ms": start, "end_ms": start + 20, "delta": "Goodbye."})
            await stream.finish_audio()

        await farewell(970, "old-signoff")
        await stream.client(Receipt(type="played", turn_id=stream.output.turn_id, samples=stream.output.sent))
        assert wrapup.confirmed(stream, 12.5) is None

        await farewell(1000, "final-signoff")
        end = public[-1]
        assert end["type"] == "audio_end"
        assert wrapup.confirmed(stream, 13.0) is None
        turn_id = stream.output.turn_id
        await stream.client(Receipt(type="played", turn_id=turn_id, samples=end["samples"]))
        assert wrapup.confirmed(stream, 13.0) is None
        assert wrapup.confirmed(stream, 14.9) is None
        assert wrapup.confirmed(stream, 15.0) == (turn_id, "Goodbye.")

    asyncio.run(scenario())


@pytest.mark.parametrize("speech,expected", [
    ("Goodbye", True), ("Thanks, goodbye!", True), ("Thanks — bye for now.", True),
    ("That's all. Take care.", True), ("Goodbye. Actually, I have another concern.", False),
    ("Is it time to say goodbye?", False), ("When should I come in? Goodbye.", False),
    ("I wasn't ready to say goodbye.", False), ("Thanks for talking with me.", False),
])
def test_played_signoff_requires_a_terminal_farewell(speech, expected):
    assert is_clear_farewell(speech) is expected


def test_timestamped_playout_correction_and_caption_isolation():
    async def scenario():
        public, evidence, sent = [], [], []
        async def emit(event):
            public.append(event)
        async def send(event):
            sent.append(event)
        stream = LiveStream(uuid4(), SimpleNamespace(send=send), emit, lambda *args: evidence.append(args))
        audio = dict(type="session.output_audio.delta", start_ms=100, end_ms=200,
                     delta=base64.b64encode(b"\x00\x10" * 2400).decode())
        fragment = dict(type="session.output_transcript.delta", start_ms=110, end_ms=190,
                        event_id="out1", delta="Usually.")
        await stream.client(Audio(type="audio", seq=0, pcm=audio["delta"]))
        await stream.provider(fragment)
        await stream.provider(audio)
        await stream.provider(audio)
        assert len([p for p in public if p["type"] == "audio"]) == 1
        await stream.provider({"type": "session.updated", "session": {"instructions": "private-marker"}})
        await stream.finish_audio()
        assert not any(p["type"] == "caption" for p in public)
        item = stream.output
        await stream.client(Receipt(type="played", turn_id=item.turn_id, samples=2400))
        assert evidence[-1][3]["text"] == "Usually."
        await stream.client(Receipt(type="cutoff", turn_id=item.turn_id, samples=1000))
        assert evidence[-1][3]["text"] == "" and evidence[-1][3]["delivery"] == "partial"
        assert sent[-1]["type"] == "session.thinking.append"
        assert sent[-1]["delegation_id"] is None and sent[-1]["event_id"] == f"cutoff-{item.turn_id}"
        await stream.provider({**fragment, "event_id":"in1", "type":"session.input_transcript.delta", "delta":"How "})
        await stream.provider({**fragment, "event_id":"in2", "type":"session.input_transcript.delta", "delta":"often?"})
        assert public[-1] == {"type": "caption", "turn_id": str(stream.student.turn_id), "speaker": "student",
                              "text": "How often?", "start_ms": 110}
        assert stream.learner_evidence_pending and evidence[-1][3]["text"] == ""
        await stream.finalize_learner()
        assert evidence[-1][3]["text"] == "How often?"
        assert "private-marker" not in json.dumps(public)
        with pytest.raises(MediaFault):
            await stream.provider({**audio, "end_ms": 290})
    asyncio.run(scenario())


@pytest.mark.parametrize("boundary", ["silence", "audio_gap", "quiet_audio", "second_block"])
def test_patient_caption_at_played_block_boundary(boundary):
    async def scenario():
        public = []

        async def emit(event):
            public.append(event)

        async def send(event):
            pass

        stream = LiveStream(uuid4(), SimpleNamespace(send=send), emit, lambda *args: None)
        voice, silence = b"\x00\x10" * 2400, bytes(4800)

        async def audio(start, pcm):
            await stream.provider(dict(type="session.output_audio.delta", start_ms=start, end_ms=start + 100,
                                       delta=base64.b64encode(pcm).decode()))

        await stream.client(Audio(type="audio", seq=0, pcm=base64.b64encode(voice).decode()))
        if boundary != "audio_gap":
            await audio(0, b"\x01\x00" * 2400 if boundary == "quiet_audio" else silence)
        await audio(100, voice)
        item = stream.output
        await stream.provider(dict(type="session.output_transcript.delta", event_id="out_boundary",
                                   start_ms=50, end_ms=650 if boundary == "second_block" else 550,
                                   delta="I woke up tired."))
        for start in range(200, 600, 100):
            await audio(start, silence)
        if boundary == "second_block":
            await audio(600, voice)
            second = stream.output
            await stream.finish_audio()
            await stream.client(Receipt(type="played", turn_id=second.turn_id, samples=second.sent))
        assert item.completed and not item.public()["text"]
        assert not any(event["type"] == "caption" for event in public)
        await stream.client(Receipt(type="played", turn_id=item.turn_id, samples=item.sent))
        if boundary == "silence":
            assert item.public()["text"] == "I woke up tired."
            await stream.client(Receipt(type="cutoff", turn_id=item.turn_id, samples=1000))
            assert item.public()["delivery"] == "partial" and not item.public()["text"]
        else:
            assert not any(event["type"] == "caption" for event in public)

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["silence", "unknown_audio", "whitespace"])
def test_unmatched_output_fragment_requires_possible_spoken_content(kind):
    async def scenario():
        evidence = []

        async def emit(_):
            pass

        stream = LiveStream(uuid4(), None, emit, lambda *args: evidence.append(args[3]))
        await stream.provider({"type": "session.input_transcript.delta", "event_id": "first",
                               "start_ms": 10, "end_ms": 40, "delta": "Hello."})
        await stream.provider({"type": "session.output_audio.delta", "start_ms": 100, "end_ms": 200,
                               "delta": base64.b64encode(bytes(4800)).decode()})
        await stream.provider({"type": "session.output_transcript.delta", "event_id": "out",
                               "start_ms": 110 if kind == "silence" else 90, "end_ms": 190,
                               "delta": "  " if kind == "whitespace" else "Hello there."})
        patient = [turn for turn in evidence if turn["speaker"] == "patient"]
        if kind == "unknown_audio":
            assert len(patient) == 1 and patient[0]["delivery"] == "unverified" and not patient[0]["text"]
        else:
            assert patient == []

    asyncio.run(scenario())


@pytest.mark.parametrize("end_padding", ["digital_silence", "missing_audio", "quiet_audio", "voiced_audio"])
def test_end_drain_aligns_only_exact_silence_around_previous_playout(end_padding):
    async def scenario():
        public, evidence = [], []
        reflected = asyncio.Queue()

        async def emit(frame):
            public.append(frame)

        async def request_close():
            pass

        peer = SimpleNamespace(request_close=request_close, reflected=SimpleNamespace(receive=reflected.get),
                               terminal=lambda event: event["type"] == "session.closed")
        stream = LiveStream(uuid4(), peer, emit, lambda *args: evidence.append(args[3]))
        await stream.provider({"type": "session.input_transcript.delta", "event_id": "first",
                               "start_ms": 10, "end_ms": 40, "delta": "Hi."})
        await stream.provider({"type": "session.output_audio.delta", "start_ms": 100, "end_ms": 200,
                               "delta": base64.b64encode(b"\x00\x10" * 2400).decode()})
        await stream.finish_audio()
        item = stream.output
        await stream.client(Receipt(type="played", turn_id=item.turn_id, samples=item.sent))
        await stream.provider({"type": "session.output_transcript.delta", "event_id": "out",
                               "start_ms": 110, "end_ms": 270, "delta": "Hello there."})
        if end_padding != "missing_audio":
            pcm = {"digital_silence": b"\x00\x00", "quiet_audio": b"\x01\x00", "voiced_audio": b"\x00\x10"}
            await reflected.put({"type": "session.output_audio.delta", "start_ms": 200, "end_ms": 300,
                                 "delta": base64.b64encode(pcm[end_padding] * 2400).decode()})
        await reflected.put({"type": "session.closed"})
        audio_before_end = [frame for frame in public if frame["type"] == "audio"]

        await stream.settle()

        assert [frame for frame in public if frame["type"] == "audio"] == audio_before_end
        turns = {turn["id"]: turn for turn in evidence}
        if end_padding == "digital_silence":
            assert item.public()["text"] == "Hello there."
            assert not any(turn["delivery"] == "unverified" for turn in turns.values())
        else:
            assert item.public()["text"] == ""
            assert evidence[-1]["delivery"] == "unverified" and not evidence[-1]["text"]

    asyncio.run(scenario())


def test_live_pin_and_retention_gate(monkeypatch):
    for k, value in {"AVELIUS_VOICE_MODE":"openai", "OPENAI_REALTIME_API_KEY":"fictional",
                     "OPENAI_REALTIME_MODEL":"gpt-live-1.1", "AVELIUS_VOICE_MAX_SECONDS":"60"}.items():
        monkeypatch.setenv(k, value)
    monkeypatch.delenv("AVELIUS_OPENAI_RETENTION_VERIFIED", raising=False)
    assert not realtime.available()
    monkeypatch.setenv("AVELIUS_OPENAI_RETENTION_VERIFIED", "1")
    assert realtime.available()
    assert realtime.LIVE_CONFIG_VERSION == "live-en-v1/gpt-live-1.1"


def test_live_listening_silence_and_late_input_caption_do_not_cut_the_reply():
    async def scenario():
        public, observations, commands = [], [], []

        async def emit(frame):
            public.append(frame)

        async def send(command):
            commands.append(command)

        stream = LiveStream(uuid4(), SimpleNamespace(send=send), emit, lambda *args: observations.append(args))
        async def audio(start, pcm):
            await stream.provider(dict(type="session.output_audio.delta", start_ms=start,
                                       end_ms=start + len(pcm) // 48, delta=base64.b64encode(pcm).decode()))

        silence, voice = bytes(4800), b"\x00\x11" * 2400
        for start in range(0, 5200, 100):
            await audio(start, voice if start == 1000 else silence)
        assert not public and not observations and not stream.items

        await stream.client(Audio(type="audio", seq=0, pcm=base64.b64encode(silence).decode()))
        await audio(5100, voice)  # Repeated range from before the learner spoke.
        await stream.provider(dict(type="session.output_transcript.delta", event_id="early",
                                   start_ms=5000, end_ms=5070, delta="Unprompted greeting"))
        assert not public and not stream.items
        await stream.client(Audio(type="audio", seq=1, pcm=base64.b64encode(voice).decode()))
        await audio(5200, voice)
        first = stream.output
        await stream.provider(dict(type="session.input_transcript.delta", event_id="in_1",
                                   start_ms=5210, end_ms=5270, delta="Hello"))
        await stream.provider(dict(type="session.output_transcript.delta", event_id="out_1",
                                   start_ms=5210, end_ms=5290, delta="Hi"))
        for start in range(5300, 6100, 100):
            await audio(start, silence)
        assert first.completed and not first.stopped and all(c["type"] == "session.input_audio.append" for c in commands)
        await stream.client(Receipt(type="played", turn_id=first.turn_id, samples=first.sent))
        assert [(f["speaker"], f["text"]) for f in public if f["type"] == "caption"] == [
            ("student", "Hello"), ("patient", "Hi")]
        assert len([f for f in public if f["type"] == "audio_end"]) == 1

        await audio(6100, voice)
        second = stream.output
        assert second.turn_id != first.turn_id
        await stream.client(Receipt(type="cutoff", turn_id=second.turn_id, samples=1200))
        assert second.stopped and not first.stopped
        await audio(6200, silence)
        await audio(6300, voice)
        assert stream.output.turn_id != second.turn_id
        assert public[-1]["type"] == "audio" and public[-1]["offset_samples"] == 0

    asyncio.run(scenario())
