import asyncio
import json
from types import SimpleNamespace

import pytest

from app.live import LivePeer
from app.realtime import session_settings


def test_patient_instructions_keep_hesitation_conversational_and_the_card_intact():
    card = {"name": "Nia", "voice": "coral", "delivery": "Hesitant when asked about a test."}
    instructions, saved_card = session_settings(card)["instructions"].split("\n", maxsplit=1)
    assert "Wait silently for the caller to speak first" in instructions
    assert "respond to it in your next turn" in instructions
    assert "ask one concrete question that would help you decide" in instructions
    assert "follow each disclosure condition and uncertainty" in instructions
    assert json.loads(saved_card) == card


def test_repair_cues_one_complete_holding_reply_without_blocking_audio_or_leaking_it():
    async def scenario():
        primary_events, reflected_events = asyncio.Queue(), asyncio.Queue()
        sending, release = asyncio.Event(), asyncio.Event()
        sent = []

        async def send(frame):
            sent.append(frame)
            if frame["type"] == "session.commentary.append":
                sending.set()
                await release.wait()

        peer = LivePeer(SimpleNamespace(send=send, receive=primary_events.get), None, None)
        peer.reflected = SimpleNamespace(receive=reflected_events.get)
        peer.reader = asyncio.create_task(peer.monitor())
        try:
            for actual_reply in ("I'm thinking about making the appointment.", "Let me think. What would the test involve?",
                                 "What do you think?", "Just thinking, 5."):
                assert not peer.offer_conversation_repair("not-filler", actual_reply)
            assert peer.offer_conversation_repair("repair-1", "I’m thinking that, through…")
            await asyncio.wait_for(sending.wait(), 1)
            assert not peer.offer_conversation_repair("repair-2", "Just thinking.")
            assert not peer.offer_farewell("pending-repair")
            mic = {"type": "session.input_audio.append", "audio": "AAA="}
            await asyncio.wait_for(peer.send(mic), 1)
            assert sent[-1] == mic
            assert sent[0]["event_id"] == "repair-1" and sent[0]["delegation_id"] is None
            assert "thinking that" not in sent[0]["content"]
            release.set()
            await peer.repair_writer

            error = {"type": "error", "error": {"client_event_id": "repair-1", "code": "invalid_request_error"}}
            await primary_events.put(error)
            await reflected_events.put(error)
            audio = {"type": "session.output_audio.delta", "delta": "AAA=", "start_ms": 0, "end_ms": 1}
            await reflected_events.put(audio)
            await asyncio.sleep(0)
            assert await peer.receive() == audio
            assert not peer.failed

            assert not peer.offer_farewell("during-reply-window")
            peer.repair_cued_at = float("-inf")
            assert peer.offer_farewell("farewell-1")
            await peer.farewell_writer
            assert sent[-1]["event_id"] == "farewell-1"
            assert sent[-1]["type"] == "session.instructions.append" and sent[-1]["delegation_id"] is None
            assert "<say>Goodbye.</say>" in sent[-1]["content"]
        finally:
            peer.reader.cancel()
            await asyncio.gather(peer.reader, return_exceptions=True)
            await peer.finish()

    asyncio.run(scenario())


@pytest.mark.parametrize("cue", ["farewell", "repair"])
def test_repair_does_not_override_farewell_or_keep_writing_on_close(cue):
    async def scenario():
        started, cancelled = asyncio.Event(), asyncio.Event()
        never_returns = asyncio.Event()
        sent = []
        event_type = "session.instructions.append" if cue == "farewell" else "session.commentary.append"

        async def send(frame):
            sent.append(frame["type"])
            if frame["type"] == event_type:
                started.set()
                try:
                    await never_returns.wait()
                finally:
                    cancelled.set()

        peer = LivePeer(SimpleNamespace(send=send), None, None)
        peer.reader = asyncio.create_task(never_returns.wait())
        try:
            if cue == "farewell":
                assert peer.offer_farewell(cue)
            else:
                assert peer.offer_conversation_repair(cue, "Just thinking.")
            await asyncio.wait_for(started.wait(), 1)
            assert not peer.offer_conversation_repair("repair", "I need to think.")
            await asyncio.wait_for(peer.request_close(), 1)
            assert cancelled.is_set()
            assert not peer.offer_conversation_repair("late", "Just thinking.")
            assert sent == [event_type, "session.close"]
        finally:
            peer.reader.cancel()
            await asyncio.gather(peer.reader, return_exceptions=True)
            await peer.finish()

    asyncio.run(scenario())


def delegation(key="delegate_1", offset=100):
    return {"type": "session.delegation.created", "event_id": "evt_1", "offset_ms": offset, "untrusted": "secret-words",
            "delegation": {"id": key, "type": "delegation", "target": "client"}}


def test_private_delegation_dedupes_both_sockets_and_returns_no_payload_or_tool_result():
    async def scenario():
        primary_events, reflected_events = asyncio.Queue(), asyncio.Queue()
        quiet_sent = asyncio.Event()
        sent = []

        async def send(frame):
            sent.append(frame)
            if frame["type"] == "session.thinking.append":
                quiet_sent.set()

        peer = LivePeer(SimpleNamespace(send=send, receive=primary_events.get), None, None)
        peer.reflected = SimpleNamespace(receive=reflected_events.get)
        peer.reader = asyncio.create_task(peer.monitor())
        try:
            event = delegation()
            await primary_events.put(event)
            await asyncio.wait_for(quiet_sent.wait(), 1)
            await reflected_events.put({**event, "event_id": "evt_reflection"})
            await reflected_events.put(delegation("invalid key"))
            await reflected_events.put(delegation("bad_range", offset=-1))
            await reflected_events.put({**event, "delegation": {**event["delegation"], "target": "responses"}})
            frame = {"type": "session.output_audio.delta", "delta": "AAA=", "start_ms": 0, "end_ms": 1}
            await reflected_events.put(frame)
            assert await peer.receive() == frame
            assert sent == [{"type": "session.thinking.append", "delegation_id": "delegate_1",
                             "event_id": "quiet-delegate_1", "content": ""}]
            assert not peer.offer_conversation_repair("other", "Just thinking.")
            assert peer.offer_pending_delegation(50, None)
            await peer.delegation_writer
            assert sent[-1]["type"] == "session.commentary.append" and sent[-1]["delegation_id"] == "delegate_1"
            assert not peer.offer_pending_delegation(50, None)
            assert "secret-words" not in json.dumps(sent)

            error = {"type": "error", "error": {"client_event_id": sent[-1]["event_id"]}}
            await primary_events.put(error)
            await reflected_events.put(error)
            await reflected_events.put(frame)
            assert await peer.receive() == frame
            assert not peer.failed
        finally:
            peer.reader.cancel()
            await asyncio.gather(peer.reader, return_exceptions=True)
            await peer.finish()

    asyncio.run(scenario())


def test_delegation_drops_earlier_offsets_after_newer_work_and_respects_spoken_answers():
    async def scenario():
        sent = []

        async def send(frame):
            sent.append(frame)

        peer = LivePeer(SimpleNamespace(send=send), None, None)
        peer.record_delegation(delegation("more_recent", offset=1000))
        await peer.delegation_writer
        peer.record_delegation(delegation("older", offset=500))
        assert peer.latest_delegation[0] == "more_recent"
        assert not peer.offer_pending_delegation(1001, None)

        peer.record_delegation(delegation("already_answered", offset=2000))
        await peer.delegation_writer
        assert not peer.offer_pending_delegation(1500, SimpleNamespace(start_ms=2200, played=True, text="I'm a little worried about the test."))
        assert [frame["type"] for frame in sent] == ["session.thinking.append", "session.thinking.append"]

    asyncio.run(scenario())
