import asyncio
import base64
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.live_stream import LiveStream
from app.media_protocol import MediaFault, Receipt


@pytest.mark.parametrize("late_audio", [False, True])
def test_short_follow_up_keeps_the_patient_reply_between_learner_turns(late_audio):
    async def run():
        revisions = {}

        async def emit(_):
            pass

        def observe(_, item_key, version, turn, evidence):
            revisions[item_key] = turn

        stream = LiveStream(uuid4(), None, emit, observe)

        async def fragment(speaker, key, start, end, words):
            await stream.provider({"type": f"session.{speaker}_transcript.delta", "event_id": key,
                                   "start_ms": start, "end_ms": end, "delta": words})

        async def audio(start, end, audible):
            sample = b"\x00\x10" if audible else b"\x00\x00"
            await stream.provider({"type": "session.output_audio.delta", "start_ms": start, "end_ms": end,
                                   "delta": base64.b64encode(sample * (24 * (end - start))).decode()})

        await fragment("input", "question", 100, 420, "How are you?")
        first_turn = stream.student.turn_id
        if late_audio:
            await fragment("input", "followup", 1030, 1220, "Since")
        await audio(540, 920, True)
        await fragment("output", "reply", 540, 920, "A bit tired.")
        await stream.finish_audio()
        await stream.client(Receipt(type="played", turn_id=stream.output.turn_id, samples=stream.output.sent))
        await audio(920, 1400, False)
        if not late_audio:
            await fragment("input", "followup", 1030, 1220, "Since")
        await fragment("input", "followup-ending", 1230, 1360, " when?")
        await fragment("input", "followup-ending", 1230, 1360, " when?")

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
                               "end_ms": 720, "delta": "Then what?"})
        assert len(captured) == 1
        await stream.settle()
        assert [t["text"] for t in captured] == ["What happened?", "Then what?"]

    asyncio.run(run())
