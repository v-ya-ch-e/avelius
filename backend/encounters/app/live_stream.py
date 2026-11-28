"""Project timestamped GPT-Live audio and transcript fragments onto Avelius turns."""
import asyncio
import base64
import time

from .media_protocol import FRAME_BYTES, SAMPLE_RATE, UPSTREAM_MESSAGE_BYTES, MediaFault, pcm_bytes
from .media_stream import Stream, identifier


class LiveStream(Stream):
    def __init__(self, attempt_id, peer, emit, observe):
        super().__init__(attempt_id, peer, emit, observe)
        self.output = None
        self.output_end = 0
        self.last_audio = 0
        self.student = None
        self.student_end = 0
        self.spans = {}
        self.fragments = []

    async def microphone(self, frame):
        await self.peer.send({"type": "session.input_audio.append", "audio": frame.pcm})

    async def provider(self, event):
        kind = event["type"]
        if kind == "session.output_audio.delta":
            return await self.audio(event)
        if kind in {"error", "session.closed"}:
            raise MediaFault("Live session ended")
        if kind not in {"session.input_transcript.delta", "session.output_transcript.delta"}:
            return
        key = identifier(event.get("event_id"))
        if key in self.seen or event.get("client_event_id"):
            return
        if len(self.seen) >= 60000:
            raise MediaFault("Call limit reached")
        self.seen.add(key)
        start, end = self.interval(event)
        words = event.get("delta")
        if not isinstance(words, str) or len(words) > 8000:
            raise MediaFault("Invalid Live transcript")
        if not words or end == start:
            return
        if kind == "session.input_transcript.delta":
            if self.student is None or start > self.student_end + 750 or start < self.student.start_ms:
                self.student = self.item("live-in-" + key, "student")
                self.student.start_ms = start
                if self.output and self.output.start_ms < start <= self.output_end and not self.output.played:
                    await self.stop_pending()
            await self.append(self.student, words, key)
            self.student_end = end
        else:
            if len(self.fragments) >= 256:
                raise MediaFault("Live transcript backlog")
            self.fragments.append((start, end, key, words))
            await self.align()

    @staticmethod
    def interval(event):
        start, end = event.get("start_ms"), event.get("end_ms")
        if type(start) is not int or type(end) is not int or not 0 <= start <= end <= 3_600_000:
            raise MediaFault("Missing Live audio range")
        return start, end

    async def append(self, item, text, key):
        if len(item.text) + len(text) > 8000:
            raise MediaFault("Transcript too long")
        item.text += text
        item.final = True
        await self.publish(item, key)

    async def align(self):
        pending = []
        for start, end, key, text in self.fragments:
            # A whole fragment must belong to one contiguous audio block. A cut
            # invalidates the entire block, even when part of it was rendered.
            item = next((item for item, last in reversed(self.spans.values())
                         if item.start_ms <= start and end <= last), None)
            if item is not None:
                await self.append(item, text, key)
            elif end <= self.output_end:
                missing = self.item("live-gap-" + key, "patient")
                missing.start_ms = start
                missing.stopped = True
                await self.publish(missing, key)
            else:
                pending.append((start, end, key, text))
        self.fragments = pending

    async def finish_audio(self):
        item = self.output
        if item and not item.completed:
            item.completed = item.audio_done = True
            if not item.stopped and item.sent:
                await self.emit({"type": "audio_end", "turn_id": str(item.turn_id), "samples": item.sent})
            await self.publish(item, "block-" + item.key)

    async def audio(self, event):
        start, end = self.interval(event)
        pcm = pcm_bytes(event.get("delta"), UPSTREAM_MESSAGE_BYTES)
        if (end - start) * (SAMPLE_RATE // 1000) != len(pcm) // 2:
            raise MediaFault("Inconsistent Live audio range")
        if end <= self.output_end:
            return
        if start < self.output_end:
            raise MediaFault("Overlapping Live audio ranges")
        if self.output is None or start != self.output_end or self.output.completed or start - self.output.start_ms >= 5000:
            await self.finish_audio()
            self.output = self.item(f"live-out-{start}", "patient")
            self.output.start_ms = start
            self.output.stopped = self.detached
        item = self.output
        self.last_audio = time.monotonic()
        self.output_end = end
        self.spans[item.key] = (item, end)
        if not item.stopped:
            for pos in range(0, len(pcm), FRAME_BYTES):
                part = pcm[pos:pos + FRAME_BYTES]
                await self.emit({"type": "audio", "turn_id": str(item.turn_id), "offset_samples": item.sent,
                                 "pcm": base64.b64encode(part).decode()})
                item.sent += len(part) // 2
        await self.align()

    async def check_cutoffs(self):
        if self.peer.failed or self.peer.reader.done():
            raise MediaFault("Live session ended")
        if self.output and time.monotonic() - self.last_audio >= 0.4:
            await self.finish_audio()

    async def truncate(self, item, samples):
        if item.truncated:
            return
        item.stopped = item.truncated = True
        item.played = False
        item.played_samples = samples
        await self.publish(item, "cut-" + item.key)
        await self.peer.send({"type": "session.thinking.append", "delegation_id": None,
                              "content": "Playback of your previous speech was interrupted. Do not assume "
                                         "the caller heard the rest. Listen to their next words."})

    async def stop_pending(self, *, detach=False):
        for item, _ in self.spans.values():
            if not item.played and not item.stopped:
                await self.emit({"type": "stop", "turn_id": str(item.turn_id)})
                await self.truncate(item, 0)

    async def settle(self):
        # The local device is silent. Collect final transcription without forwarding new audio.
        await self.peer.request_close()
        try:
            async with asyncio.timeout(6):
                while True:
                    event = await self.peer.reflected.receive()
                    if self.peer.terminal(event):
                        break
                    if event["type"] in {"session.input_transcript.delta", "session.output_transcript.delta"}:
                        await self.provider(event)
        except (TimeoutError, MediaFault):
            pass
        for start, _, key, _ in self.fragments:
            missing = self.item("live-gap-" + key, "patient")
            missing.start_ms = start
            missing.stopped = True
            await self.publish(missing, key)
        for item, _ in self.spans.values():
            if not item.played:
                item.stopped = True
                await self.publish(item, "end-" + item.key)
