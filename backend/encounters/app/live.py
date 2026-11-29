"""One private GPT-Live session with a timestamped copy of the outbound PCM stream."""
import asyncio
import hashlib
import logging
import os
from contextlib import AsyncExitStack, asynccontextmanager, suppress

from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus, WebSocketException

from .media_protocol import MediaFault, SAMPLE_RATE, UPSTREAM_MESSAGE_BYTES
from .media_stream import identifier
from .realtime import LIVE_MODEL, SocketPeer, session_settings

URL = "wss://api.openai.com/v1/live/sessions"
log = logging.getLogger(__name__)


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
        self.farewell_applied_at = None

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
            if event["type"] == "error":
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
            if not self.optional_rejection(event):
                self.terminal(event)
                return event
        raise MediaFault("Live session ended")

    def optional_rejection(self, event):
        if event["type"] != "error":
            return False
        error = event.get("error")
        key = error.get("client_event_id") if isinstance(error, dict) else None
        return isinstance(key, str) and (key in self.cutoff_events or key == self.farewell_event)

    def record_farewell_ack(self, event):
        if (self.farewell_event and self.farewell_applied_at is None and event["type"] == "session.commentary.appended"
                and event.get("client_event_id") == self.farewell_event):
            offset = event.get("end_ms")
            if type(offset) is int and 0 <= offset <= 3_600_000:
                self.farewell_applied_at = offset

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
        if self.closing or self.farewell_writer is not None:
            return False
        self.farewell_event = event_id
        self.farewell_writer = asyncio.create_task(self.send_farewell(event_id))
        return True

    async def send_farewell(self, event_id):
        try:
            await self.primary.send({"type": "session.commentary.append", "delegation_id": None,
                                     "event_id": event_id, "content":
                                     "When there is a natural pause, thank the caller briefly as the patient. "
                                     "Finish with 'Goodbye.' Give the caller room to respond."})
        except (TimeoutError, OSError, WebSocketException, MediaFault):
            log.warning("Live farewell context could not be sent")

    async def request_close(self):
        if not self.closing and not self.confirmed and self.reader and not self.reader.done():
            self.closing = True
            writers = [task for task in (self.cutoff_writer, self.farewell_writer) if task]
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
            tasks = [task for task in (self.reader, self.cutoff_writer, self.farewell_writer) if task]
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
