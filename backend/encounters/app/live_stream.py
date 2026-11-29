"""Project timestamped GPT-Live audio and transcript fragments onto Avelius turns."""
import asyncio
import base64
import time
from collections import deque
from dataclasses import dataclass
from struct import iter_unpack

from .media_protocol import FRAME_BYTES, SAMPLE_RATE, UPSTREAM_MESSAGE_BYTES, MediaFault, pcm_bytes
from .media_stream import Stream, identifier

LEARNER_PAUSE_MS = 8_000
LEARNER_WORD_GAP_MS = 300
LEARNER_SETTLE_SECONDS = 0.9
OUTPUT_ALIGNMENT_SECONDS = 0.6
OPENING_RMS = 100
LEARNER_SPEECH_RMS = 300
RECOVERY_QUIET_SECONDS = 0.8
RECOVERY_WINDOW_SECONDS = 6


@dataclass(frozen=True)
class InputFragment:
    start: int
    end: int
    key: str
    words: str
    arrived: float


class LiveStream(Stream):
    def __init__(self, attempt_id, peer, emit, observe):
        super().__init__(attempt_id, peer, emit, observe)
        self.output = None
        self.output_end = 0
        self.last_audio = 0
        self.last_audible_end = 0
        self.delegation_repaired_output = None
        self.learner_started = False
        self.onset_samples = 0
        self.track_learner_speech = False
        self.last_learner_speech = float("-inf")
        self.silent_opening_end = 0
        self.student = None
        self.student_end = 0
        self.student_parts = []
        self.last_learner_fragment = float("-inf")
        self.learner_fragments = deque()
        self.spans = {}
        self.skipped_silence = deque(maxlen=256)
        self.fragments = []

    async def microphone(self, frame):
        pcm = pcm_bytes(frame.pcm, FRAME_BYTES)
        for pos in range(0, len(pcm), 960):
            chunk = pcm[pos:pos + 960]
            n = len(chunk) // 2
            # Observe near-end speech for caption settling and recovery. Forward the entire stream.
            energy = sum(v * v for v, in iter_unpack("<h", chunk))
            threshold = LEARNER_SPEECH_RMS if self.learner_started else OPENING_RMS
            self.onset_samples = self.onset_samples + n if energy >= n * threshold ** 2 else 0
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
            self.learner_fragments.append(InputFragment(start, end, key, words, time.monotonic()))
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
            fragment = self.learner_fragments[0]
            student = self.student
            patient_between = student is not None and any(
                item.sent and student.start_ms < item.start_ms <= fragment.start
                for item, _ in reversed(self.spans.values()))
            separate = (student is None or fragment.start > self.student_end + LEARNER_PAUSE_MS
                        or fragment.start < student.start_ms or patient_between)
            # Learner captions can overtake patient audio. Give the output stream time
            # to establish a speaker change without creating a turn out of missing silence.
            awaiting_output = not separate and fragment.start >= max(self.output_end, self.student_end)
            if awaiting_output and not finishing and time.monotonic() - fragment.arrived < OUTPUT_ALIGNMENT_SECONDS:
                return
            self.learner_fragments.popleft()
            if separate:
                await self.finalize_learner()
                self.start_learner(fragment)
            await self.append_learner(fragment)

    def start_learner(self, fragment):
        self.student = self.item("live-in-" + fragment.key, "student")
        self.student.start_ms = fragment.start
        self.student_end = fragment.start
        self.student_parts = []

    @staticmethod
    def learner_words(text, previous_end, fragment):
        words = fragment.words
        if (fragment.start - previous_end >= LEARNER_WORD_GAP_MS and text and not text[-1].isspace()
                and words[0].isalnum()):
            return text + " " + words
        return text + words

    async def append_learner(self, fragment, *, caption=True):
        student = self.student
        text = self.learner_words(student.text, self.student_end, fragment)
        if len(text) > 8000:
            raise MediaFault("Transcript too long")
        self.student_parts.append(fragment)
        self.student_end = max(self.student_end, fragment.end)
        self.last_learner_fragment = fragment.arrived
        student.final = False
        student.text = text
        if caption and text.strip():
            await self.caption(student, text.strip())

    @property
    def learner_evidence_pending(self):
        return bool(self.learner_fragments or (self.student and not self.student.final))

    async def finalize_learner(self):
        student = self.student
        if student and not student.final:
            student.final = True
            if student.text.strip():
                await self.publish(student, f"settled-{student.version + 1}", caption=False)

    async def learner_boundary(self, patient_start):
        student = self.student
        if not student or patient_start <= student.start_ms:
            return
        # A late reflected reply can disclose a boundary after input captions were
        # already displayed. Correct the old turn in place and keep the same first ID.
        split = next((i for i, part in enumerate(self.student_parts) if part.start >= patient_start), None)
        if split is not None:
            earlier, later = self.student_parts[:split], self.student_parts[split:]
            student.text = ""
            self.student_end = student.start_ms
            self.student_parts = earlier
            for part in earlier:
                student.text = self.learner_words(student.text, self.student_end, part)
                self.student_end = max(self.student_end, part.end)
            student.final = False
            await self.caption(student, student.text.strip())
            await self.finalize_learner()
            self.start_learner(later[0])
            for part in later:
                await self.append_learner(part, caption=False)
            await self.caption(self.student, self.student.text.strip())
        elif self.student_end <= patient_start:
            await self.finalize_learner()

    async def append(self, item, text, key):
        if len(item.text) + len(text) > 8000:
            raise MediaFault("Transcript too long")
        item.text += text
        item.final = True
        await self.publish(item, key)

    def silent_padding(self, start, end):
        return start >= end or any(first <= start and end <= last for first, last in self.skipped_silence)

    def remember_digital_silence(self, start, end, pcm):
        if pcm.count(0) != len(pcm):
            return
        if self.skipped_silence and self.skipped_silence[-1][1] == start:
            start, _ = self.skipped_silence.pop()
        self.skipped_silence.append((start, end))

    async def unavailable_output(self, start, end, key, text):
        if text.strip() and not self.silent_padding(start, end):
            missing = self.item("live-gap-" + key, "patient")
            missing.start_ms = start
            missing.final = True
            await self.publish(missing, key)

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
                await self.unavailable_output(start, end, key, text)
        self.fragments = pending

    async def finish_audio(self):
        item = self.output
        if item and not item.completed:
            item.completed = item.audio_done = True
            if not item.stopped and item.sent:
                await self.emit({"type": "audio_end", "turn_id": str(item.turn_id), "samples": item.sent})
            await self.publish(item, "block-" + item.key)

    def output_chunk(self, event):
        start, end = self.interval(event)
        pcm = pcm_bytes(event.get("delta"), UPSTREAM_MESSAGE_BYTES)
        if (end - start) * (SAMPLE_RATE // 1000) != len(pcm) // 2:
            raise MediaFault("Inconsistent Live audio range")
        return start, end, pcm

    async def audio(self, event):
        start, end, pcm = self.output_chunk(event)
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
            if not self.detached and not (item and item.stopped):
                self.remember_digital_silence(start, end, pcm)
            return
        if audible:
            self.last_audible_end = end
        new_item = item is None or item.completed or start - item.start_ms >= 30_000
        if new_item:
            await self.finish_audio()
            item = self.output = self.item(f"live-out-{start}", "patient")
            item.start_ms = start
            item.stopped = self.detached
        self.last_audio = time.monotonic()
        self.spans[item.key] = (item, end)
        if not item.stopped:
            if await self.emit({"type": "audio", "turn_id": str(item.turn_id), "offset_samples": item.sent,
                                "pcm": base64.b64encode(pcm).decode()}) is False:
                return
            item.sent += len(pcm) // 2
            if new_item:
                await self.learner_boundary(start)

    async def check_cutoffs(self):
        if self.peer.failed or self.peer.reader.done():
            raise MediaFault("Live session ended")
        await self.flush_learner()
        now = time.monotonic()
        if (not self.learner_fragments
                and now - max(self.last_learner_fragment, self.last_learner_speech) >= LEARNER_SETTLE_SECONDS):
            await self.finalize_learner()
        if self.output and now - self.last_audio >= 0.4:
            await self.finish_audio()
        self.recover_held_turn(now)

    def recover_held_turn(self, now):
        if (self.detached or not self.student or not self.student.text.strip() or self.learner_evidence_pending
                or self.onset_samples or now - self.last_learner_speech < RECOVERY_QUIET_SECONDS):
            return
        item = self.output
        if ((item and now - self.last_audio < RECOVERY_QUIET_SECONDS)
                or any(turn.sent and not (turn.played or turn.stopped) for turn, _ in self.spans.values())):
            return
        if self.peer.offer_pending_delegation(self.student_parts[-1].start, item):
            self.delegation_repaired_output = item.turn_id if item else None
            return
        if (item and item.completed and item.played and not item.stopped and item.text
                and self.student_end <= item.start_ms and now - self.last_audio < RECOVERY_WINDOW_SECONDS
                and item.turn_id != self.delegation_repaired_output):
            self.peer.offer_conversation_repair(f"conversation-{item.turn_id}", item.text)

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
                                  "The caller interrupted and heard only part of your last reply. Listen to their next "
                                  "complete thought, then answer it in character. Clarify briefly if needed."})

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
                    if event["type"] == "session.output_audio.delta":
                        start, end, pcm = self.output_chunk(event)
                        if start >= self.output_end:
                            # No new PCM is sent to the device, so only exact silence
                            # can extend the known edge of an already played range.
                            self.remember_digital_silence(start, end, pcm)
                            self.output_end = end
                    elif event["type"] in {"session.input_transcript.delta", "session.output_transcript.delta"}:
                        await self.provider(event)
        except (TimeoutError, MediaFault):
            pass
        finally:
            await self.flush_learner(finishing=True)
            await self.finalize_learner()
            await self.align()
            for start, end, key, text in self.fragments:
                await self.unavailable_output(start, end, key, text)
            for item, _ in self.spans.values():
                if not item.played:
                    item.stopped = True
                    await self.publish(item, "end-" + item.key)
