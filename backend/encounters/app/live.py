"""One private GPT-Live session with a timestamped copy of the outbound PCM stream."""
import asyncio
import hashlib
import logging
import os
import re
import time
from contextlib import AsyncExitStack, asynccontextmanager, suppress

from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus, WebSocketException

from .media_protocol import MediaFault, SAMPLE_RATE, UPSTREAM_MESSAGE_BYTES
from .media_stream import identifier
from .realtime import LIVE_MODEL, SocketPeer, session_settings

URL = "wss://api.openai.com/v1/live/sessions"
log = logging.getLogger(__name__)
HOLDING_REPLY = re.compile(
    r"(?:(?:i'm |i am )?(?:just |still )?thinking(?: (?:it|that) through)?"
    r"|(?:let me|i need to) think(?: (?:it|that) through)?"
    r"|(?:give me|i need) (?:a moment|a second)(?: to think)?)"
)
CONVERSATION_REPAIR = (
    "Give the caller a useful patient-side response to their last complete question or proposal. "
    "If unsure, say what concerns you or ask one specific question that would help you decide. "
    "Keep your character and disclosure boundaries. Give a brief response and leave room for the caller."
)
FAREWELL_INSTRUCTION = (
    "Read the following exactly once, with no introduction: "
    "<say>Goodbye.</say> "
    "Then listen. If the caller continues the conversation, respond normally in character."
)
MAX_CLIENT_DELEGATIONS = 32
DELEGATION_LIFETIME_SECONDS = 8
REPLY_AFTER_CUE_SECONDS = 2


def holding_reply(text):
    normalized = " ".join(re.sub(r"[^\w'\s]", " ", text.lower().replace("’", "'")).split())
    return HOLDING_REPLY.fullmatch(normalized) is not None


def rejected(event):
    # Only enumerated categories can cross the provider boundary into diagnostics.
    error = event.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    allowed = ("invalid_api_key", "insufficient_quota", "model_not_found", "rate_limit_exceeded",
               "invalid_request_error", "invalid_value", "permission_denied", "unsupported_value")
    return code if code in allowed else "provider_error"


class LivePeer:
    def __init__(self, primary, stack, connection_options):
        self.primary = primary
        self.stack = stack
        self.options = connection_options
        self.session_id = None
        self.reflected = None
        self.reader = None
        self.confirmed = False
        self.closing = False
        self.failed = False
        self.cutoff_events = set()
        self.cutoff_writer = None
        self.farewell_event = None
        self.farewell_writer = None
        self.farewell_context_start = None
        self.repair_event = None
        self.repair_writer = None
        self.repair_cued_at = float("-inf")
        self.delegation_ids = set()
        self.delegation_events = set()
        self.latest_delegation = None
        self.latest_delegation_offset = -1
        self.delegation_writer = None

    async def configure(self, card, history, replay):
        messages = []
        for turn in history:
            learner = turn["speaker"] == "student"
            messages.append({"type": "message", "role": "user" if learner else "assistant",
                             "content": [{"type": "input_text" if learner else "output_text", "text": turn["text"]}]})
        instructions = session_settings(card)["instructions"]
        if replay:
            instructions += ("\nResume from the supplied conversation history. Wait for the learner's next "
                             "spoken turn before answering. Do not repeat the opening or the prior exchange.")
        config = {"model": LIVE_MODEL, "instructions": instructions,
                  "audio": {"format": {"type": "audio/pcm", "rate": SAMPLE_RATE}, "output": {"voice": card["voice"]}},
                  "input": messages, "delegation": {"type": "client"}, "store": False}
        async with asyncio.timeout(12):
            await self.primary.send({"type": "session.start", "session": config})
            event = await self.primary.receive()
            session = event.get("session", {})
            if event["type"] != "session.started" or not isinstance(session, dict):
                log.warning("Live provider check: startup rejected (%s)", rejected(event))
                raise MediaFault("Live session unavailable")
            self.session_id = identifier(session.get("id"))
            self.reader = asyncio.create_task(self.monitor())
            audio = session.get("audio") or {}
            expected = {"model": LIVE_MODEL, "instructions": config["instructions"], "store": False,
                        "format": config["audio"]["format"], "voice": card["voice"], "delegation": "client"}
            returned = {"model": session.get("model"), "instructions": session.get("instructions"),
                        "store": session.get("store", False), "format": audio.get("format"),
                        "voice": (audio.get("output") or {}).get("voice"),
                        "delegation": (session.get("delegation") or {}).get("type")}
            for field, value in expected.items():
                if returned[field] != value:
                    log.warning("Live provider check: unexpected session field (%s)", field)
                    raise MediaFault("Live session configuration unavailable")
            # The primary socket has no audio timestamps. This is a second connection to
            # the SAME session. Only reflected PCM with a checked range reaches the client.
            socket = await self.stack.enter_async_context(connect(f"{URL}/{self.session_id}/attach", **self.options))
            self.reflected = SocketPeer(socket)
        return self.session_id

    async def monitor(self):
        while True:
            event = await self.primary.receive()
            self.record_farewell_ack(event)
            if event["type"] == "session.delegation.created":
                self.record_delegation(event)
            elif event["type"] == "error":
                if self.optional_rejection(event):
                    continue
                if not self.failed:
                    log.warning("Live provider check: session command rejected (%s)", rejected(event))
                self.failed = True
                # The relay stops media on error. Keep reading the authenticated
                # primary so a later terminal event can still confirm closure.
            elif self.terminal(event):
                return

    def terminal(self, event):
        if event["type"] != "session.closed":
            return False
        session = event.get("session")
        if self.session_id and isinstance(session, dict) and session.get("id") == self.session_id:
            self.confirmed = True
        return True

    async def receive(self):
        while not self.failed and not self.reader.done():
            event = await self.reflected.receive()
            self.record_farewell_ack(event)
            if event["type"] == "session.delegation.created":
                self.record_delegation(event)
                continue
            if not self.optional_rejection(event):
                self.terminal(event)
                return event
        raise MediaFault("Live session ended")

    def optional_rejection(self, event):
        if event["type"] != "error":
            return False
        error = event.get("error")
        key = error.get("client_event_id") if isinstance(error, dict) else None
        return isinstance(key, str) and (key in self.cutoff_events or key in self.delegation_events
                                         or key in (self.farewell_event, self.repair_event))

    def record_farewell_ack(self, event):
        if (self.farewell_event and self.farewell_context_start is None
                and event["type"] == "session.instructions.appended"
                and event.get("client_event_id") == self.farewell_event):
            start, end = event.get("start_ms"), event.get("end_ms")
            if type(start) is int and type(end) is int and 0 <= start <= end <= 3_600_000:
                self.farewell_context_start = start

    def record_delegation(self, event):
        metadata = event.get("delegation")
        offset = event.get("offset_ms")
        if (self.closing or self.failed or not isinstance(metadata, dict) or metadata.get("target") != "client"
                or metadata.get("type") != "delegation" or metadata.get("response_id") is not None
                or type(offset) is not int or not 0 <= offset <= 3_600_000):
            return
        try:
            identifier(event.get("event_id"))
            delegation = identifier(metadata.get("id"))
        except MediaFault:
            return
        if (delegation in self.delegation_ids or len(self.delegation_ids) >= MAX_CLIENT_DELEGATIONS
                or offset < self.latest_delegation_offset):
            return
        self.delegation_ids.add(delegation)
        self.latest_delegation_offset = offset
        self.latest_delegation = (delegation, offset, time.monotonic() + DELEGATION_LIFETIME_SECONDS)
        if self.delegation_writer is None or self.delegation_writer.done():
            # The provider cancels its scheduled acknowledgments when any context append arrives.
            # Silence this delegation without sending learner words or claiming work is in progress.
            self.send_delegation_context("session.thinking.append", delegation, "quiet", "")

    def pending_delegation(self):
        if self.latest_delegation and time.monotonic() >= self.latest_delegation[2]:
            self.latest_delegation = None
        return self.latest_delegation

    def offer_pending_delegation(self, learner_start_ms, patient):
        pending = self.pending_delegation()
        if (pending is None or self.closing or self.failed or self.farewell_event is not None
                or (self.delegation_writer and not self.delegation_writer.done())
                or (self.repair_writer and not self.repair_writer.done())):
            return False
        delegation, offset, _ = pending
        self.latest_delegation = None
        if learner_start_ms > offset or (patient and patient.start_ms >= offset and patient.played
                                       and patient.text.strip() and not holding_reply(patient.text)):
            return False
        self.repair_cued_at = time.monotonic()
        self.send_delegation_context("session.commentary.append", delegation, "resolve", CONVERSATION_REPAIR)
        return True

    def send_delegation_context(self, kind, delegation, prefix, content):
        event_id = f"{prefix}-{delegation}"
        self.delegation_events.add(event_id)
        event = {"type": kind, "delegation_id": delegation, "event_id": event_id, "content": content}
        self.delegation_writer = asyncio.create_task(self.send_optional_context(event, "delegation"))

    async def send(self, event):
        if event["type"] != "session.thinking.append":
            await self.primary.send(event)
            return
        # A burst of cutoff receipts needs at most one outstanding context update.
        # Neither writing it nor waiting for an acknowledgment should delay the mic.
        if not self.closing and (self.cutoff_writer is None or self.cutoff_writer.done()):
            self.cutoff_events.add(event["event_id"])
            self.cutoff_writer = asyncio.create_task(self.send_cutoff(event))

    async def send_cutoff(self, event):
        try:
            await self.primary.send(event)
        except (TimeoutError, OSError, WebSocketException, MediaFault):
            log.warning("Live cutoff context could not be sent")

    def offer_farewell(self, event_id):
        if (self.closing or self.farewell_writer is not None or self.pending_delegation() is not None
                or (self.delegation_writer and not self.delegation_writer.done())
                or time.monotonic() - self.repair_cued_at < REPLY_AFTER_CUE_SECONDS
                or (self.repair_writer and not self.repair_writer.done())):
            return False
        self.farewell_event = event_id
        self.farewell_writer = asyncio.create_task(self.send_optional_context(
            {"type": "session.instructions.append", "delegation_id": None,
             "event_id": event_id, "content": FAREWELL_INSTRUCTION}, "farewell"))
        return True

    def offer_conversation_repair(self, event_id, text):
        if (self.closing or self.failed or self.repair_event is not None or self.farewell_event is not None
                or self.pending_delegation() is not None or (self.delegation_writer and not self.delegation_writer.done())
                or not holding_reply(text)):
            return False
        self.repair_event = event_id
        self.repair_cued_at = time.monotonic()
        self.repair_writer = asyncio.create_task(self.send_commentary(event_id, CONVERSATION_REPAIR, "conversation repair"))
        return True

    async def send_commentary(self, event_id, content, name):
        await self.send_optional_context({"type": "session.commentary.append", "delegation_id": None,
                                          "event_id": event_id, "content": content}, name)

    async def send_optional_context(self, event, name):
        try:
            await self.primary.send(event)
        except (TimeoutError, OSError, WebSocketException, MediaFault):
            log.warning("Live %s context could not be sent", name)

    async def request_close(self):
        if not self.closing and not self.confirmed and self.reader and not self.reader.done():
            self.closing = True
            writers = [task for task in (self.cutoff_writer, self.farewell_writer, self.repair_writer,
                                         self.delegation_writer) if task]
            for task in writers:
                task.cancel()
            await asyncio.gather(*writers, return_exceptions=True)
            await self.send({"type": "session.close"})

    async def finish(self):
        try:
            if self.reader and not self.reader.done():
                await self.request_close()
                async with asyncio.timeout(2):
                    await asyncio.shield(self.reader)
        finally:
            tasks = [task for task in (self.reader, self.cutoff_writer, self.farewell_writer, self.repair_writer,
                                       self.delegation_writer) if task]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


@asynccontextmanager
async def open_live(binding):
    headers = {"Authorization": "Bearer " + os.environ["OPENAI_REALTIME_API_KEY"],
               "OpenAI-Safety-Identifier": hashlib.sha256(str(binding.attempt_id).encode()).hexdigest()}
    options = dict(additional_headers=headers, open_timeout=8, close_timeout=1, compression=None,
                   max_size=UPSTREAM_MESSAGE_BYTES, max_queue=8, proxy=None)
    try:
        async with AsyncExitStack() as stack:
            primary = await stack.enter_async_context(connect(URL, **options))
            peer = LivePeer(SocketPeer(primary), stack, options)
            try:
                yield peer
            finally:
                with suppress(TimeoutError, OSError, WebSocketException, MediaFault):
                    await peer.finish()
    except InvalidStatus as error:
        log.warning("Live provider check: WebSocket HTTP %d", error.response.status_code)
        raise MediaFault("Live connection rejected") from None
    except (TimeoutError, OSError, WebSocketException):
        log.warning("Live provider check: transport unavailable")
        raise MediaFault("Live connection interrupted") from None
