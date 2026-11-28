"""One private GPT-Live session with a timestamped copy of the outbound PCM stream."""
import asyncio
import hashlib
import os
from contextlib import AsyncExitStack, asynccontextmanager, suppress

from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from .media_protocol import MediaFault, SAMPLE_RATE, UPSTREAM_MESSAGE_BYTES
from .media_stream import identifier
from .realtime import SocketPeer, session_settings

MODEL = "gpt-live-1.1"
URL = "wss://api.openai.com/v1/live/sessions"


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

    async def configure(self, card, history, replay):
        messages = []
        if not replay:
            messages.append({"role": "developer", "content": [{"type": "input_text", "text":
                "Begin now in English with the opening from your role card, then listen."}], "type": "message"})
        for turn in history:
            learner = turn["speaker"] == "student"
            messages.append({"type": "message", "role": "user" if learner else "assistant",
                             "content": [{"type": "input_text" if learner else "output_text", "text": turn["text"]}]})
        config = {"model": MODEL, "instructions": session_settings(card)["instructions"],
                  "audio": {"format": {"type": "audio/pcm", "rate": SAMPLE_RATE}, "output": {"voice": card["voice"]}},
                  "input": messages, "delegation": {"type": "client"}, "store": False}
        async with asyncio.timeout(12):
            await self.primary.send({"type": "session.start", "session": config})
            event = await self.primary.receive()
            session = event.get("session", {})
            if event["type"] != "session.started" or not isinstance(session, dict):
                raise MediaFault("Live session unavailable")
            self.session_id = identifier(session.get("id"))
            self.reader = asyncio.create_task(self.monitor())
            audio = session.get("audio") or {}
            if (session.get("model") != MODEL or session.get("instructions") != config["instructions"]
                    or session.get("store", False) is not False or audio.get("format") != config["audio"]["format"]
                    or audio.get("output", {}).get("voice") != card["voice"]
                    or (session.get("delegation") or {}).get("type") != "client"):
                raise MediaFault("Live session configuration unavailable")
            # The primary socket has no audio timestamps. This is a second connection to
            # the SAME session. Only reflected PCM with a checked range reaches the client.
            socket = await self.stack.enter_async_context(connect(f"{URL}/{self.session_id}/attach", **self.options))
            self.reflected = SocketPeer(socket)
        return self.session_id

    async def monitor(self):
        while True:
            event = await self.primary.receive()
            if event["type"] == "error":
                raise MediaFault("Live session reported an error")
            if event["type"] == "session.closed":
                self.confirmed = (event.get("session") or {}).get("id") == self.session_id
                return

    async def receive(self):
        if self.reader.done():
            raise MediaFault("Live session ended")
        return await self.reflected.receive()

    async def send(self, event):
        await self.primary.send(event)

    async def request_close(self):
        if not self.closing and self.reader and not self.reader.done():
            self.closing = True
            await self.send({"type": "session.close"})

    async def finish(self):
        try:
            if self.reader and not self.reader.done():
                await self.request_close()
                async with asyncio.timeout(2):
                    await asyncio.shield(self.reader)
        finally:
            if self.reader:
                self.reader.cancel()
                await asyncio.gather(self.reader, return_exceptions=True)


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
    except (TimeoutError, OSError, WebSocketException):
        raise MediaFault("Live connection interrupted") from None
