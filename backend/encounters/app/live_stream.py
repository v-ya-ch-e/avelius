"""Project timestamped GPT-Live audio and transcript fragments onto Avelius turns."""
import asyncio
import base64
import time
from collections import deque
from struct import iter_unpack

from .media_protocol import FRAME_BYTES, SAMPLE_RATE, UPSTREAM_MESSAGE_BYTES, MediaFault, pcm_bytes
from .media_stream import Stream, identifier

LEARNER_PAUSE_MS = 750
OUTPUT_ALIGNMENT_SECONDS = 0.6


class LiveStream(Stream):
    def __init__(self, attempt_id, peer, emit, observe):
        super().__init__(attempt_id, peer, emit, observe)
        self.output = None
        self.output_end = 0
        self.last_audio = 0
        self.last_audible_end = 0
        self.learner_started = False
        self.onset_samples = 0
        self.track_learner_speech = False
        self.last_learner_speech = float("-inf")
        self.silent_opening_end = 0
        self.student = None
        self.student_end = 0
        self.learner_fragments = deque()
        self.spans = {}
        self.skipped_silence = deque(maxlen=256)
        self.fragments = []

    async def microphone(self, frame):
        if not self.learner_started or self.track_learner_speech:
            pcm = pcm_bytes(frame.pcm, FRAME_BYTES)
            for pos in range(0, len(pcm), 960):
                chunk = pcm[pos:pos + 960]
                n = len(chunk) // 2
                # Only gate unsolicited opening audio. Always send the whole microphone stream.
                energy = sum(v * v for v, in iter_unpack("<h", chunk))
                self.onset_samples = self.onset_samples + n if energy >= n * 100 ** 2 else 0
                if self.onset_samples >= SAMPLE_RATE * 60 // 1000:
                    self.learner_started = True
                    self.last_learner_speech = time.monotonic()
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
            self.learner_started = True
            if len(self.learner_fragments) >= 128:
                raise MediaFault("Live transcript backlog")
            self.learner_fragments.append((start, end, key, words, time.monotonic() + OUTPUT_ALIGNMENT_SECONDS))
            await self.flush_learner()
        else:
            if not self.learner_started or start < self.silent_opening_end:
                return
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

    async def flush_learner(self, *, finishing=False):
        while self.learner_fragments:
            start, end, key, words, deadline = self.learner_fragments[0]
            student = self.student
            patient_between = student is not None and any(
                student.start_ms < item.start_ms <= start for item, _ in reversed(self.spans.values()))
            separate = (student is None or start > self.student_end + LEARNER_PAUSE_MS
                        or start < student.start_ms or patient_between)
            # Input captions can overtake reflected PCM. A short gap alone does not
            # establish a continuous learner turn until the output clock reaches it.
            awaiting_output = not separate and start >= self.output_end and start >= self.student_end
            if awaiting_output and not finishing and time.monotonic() < deadline:
                return
            self.learner_fragments.popleft()
            if separate or awaiting_output:
                self.student = self.item("live-in-" + key, "student")
                self.student.start_ms = start
                self.student_end = end
            else:
                self.student_end = max(self.student_end, end)
            await self.append(self.student, words, key)

    async def append(self, item, text, key):
        if len(item.text) + len(text) > 8000:
            raise MediaFault("Transcript too long")
        item.text += text
        item.final = True
        await self.publish(item, key)

    def silent_padding(self, start, end):
        return start >= end or any(first <= start and end <= last for first, last in self.skipped_silence)

    async def align(self):
        pending = []
        for start, end, key, text in self.fragments:
            if end > self.output_end:
                pending.append((start, end, key, text))
                continue
            # A fragment may include omitted digital silence at either edge. All
            # other samples must belong to one block with its own playout receipt.
            item = next((item for item, last in reversed(self.spans.values())
                         if item.start_ms < end and start < last
                         and self.silent_padding(start, item.start_ms) and self.silent_padding(last, end)), None)
            if item is not None:
                await self.append(item, text, key)
            else:
                missing = self.item("live-gap-" + key, "patient")
                missing.start_ms = start
                missing.final = True
                await self.publish(missing, key)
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
        if not self.learner_started:
            self.silent_opening_end = self.output_end = end
            return
        if start != self.output_end:
            await self.finish_audio()
        for pos in range(0, len(pcm), FRAME_BYTES):
            part = pcm[pos:pos + FRAME_BYTES]
            part_start = start + pos // (2 * (SAMPLE_RATE // 1000))
            part_end = part_start + len(part) // (2 * (SAMPLE_RATE // 1000))
            await self.audio_part(part_start, part_end, part)
        self.output_end = end
        await self.flush_learner()
        await self.align()

    async def audio_part(self, start, end, pcm):
        # Reflected Live output includes a clocked PCM stream during listening.
        # Keep short intra-word pauses, but don't make turns out of digital silence.
        audible = any(abs(sample) > 8 for sample, in iter_unpack("<h", pcm))
        item = self.output
        if not audible and (item is None or item.completed or item.stopped or start - self.last_audible_end >= 240):
            if item and not item.completed:
                await self.finish_audio()
            if not self.detached and not (item and item.stopped) and pcm.count(0) == len(pcm):
                if self.skipped_silence and self.skipped_silence[-1][1] == start:
                    start, _ = self.skipped_silence.pop()
                self.skipped_silence.append((start, end))
            return
        if audible:
            self.last_audible_end = end
        if item is None or item.completed or start - item.start_ms >= 30_000:
            await self.finish_audio()
            item = self.output = self.item(f"live-out-{start}", "patient")
            item.start_ms = start
            item.stopped = self.detached
        self.last_audio = time.monotonic()
        self.spans[item.key] = (item, end)
        if not item.stopped:
            await self.emit({"type": "audio", "turn_id": str(item.turn_id), "offset_samples": item.sent,
                             "pcm": base64.b64encode(pcm).decode()})
            item.sent += len(pcm) // 2

    async def check_cutoffs(self):
        if self.peer.failed or self.peer.reader.done():
            raise MediaFault("Live session ended")
        await self.flush_learner()
        if self.output and time.monotonic() - self.last_audio >= 0.4:
            await self.finish_audio()

    async def truncate(self, item, samples):
        if item.truncated:
            return
        if item.completed and item.sent and samples == item.sent and not item.stopped:
            item.played = True
            item.played_samples = samples
            await self.publish(item, "played-before-cut-" + item.key)
            return
        item.stopped = item.truncated = True
        item.played = False
        item.played_samples = samples
        await self.publish(item, "cut-" + item.key)
        if not self.detached:
            await self.peer.send({"type": "session.thinking.append", "delegation_id": None,
                                  "event_id": f"cutoff-{item.turn_id}", "content":
                                  "The caller interrupted and heard only part of your reply. Listen and let them finish."})

    async def stop_pending(self, *, detach=False):
        for item, _ in self.spans.values():
            if not item.played and not item.stopped:
                await self.emit({"type": "stop", "turn_id": str(item.turn_id)})
                await self.truncate(item, 0)

    async def settle(self):
        # The local device is silent. Collect final transcription without forwarding new audio.
        try:
            await self.peer.request_close()
            async with asyncio.timeout(6):
                while True:
                    event = await self.peer.reflected.receive()
                    if self.peer.terminal(event):
                        break
                    if event["type"] in {"session.input_transcript.delta", "session.output_transcript.delta"}:
                        await self.provider(event)
        except (TimeoutError, MediaFault):
            pass
        finally:
            await self.flush_learner(finishing=True)
        for start, _, key, _ in self.fragments:
            missing = self.item("live-gap-" + key, "patient")
            missing.start_ms = start
            missing.final = True
            await self.publish(missing, key)
        for item, _ in self.spans.values():
            if not item.played:
                item.stopped = True
                await self.publish(item, "end-" + item.key)
