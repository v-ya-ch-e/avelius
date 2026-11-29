"""Translate private provider events and device playout into bounded, public turns."""
import base64
import re
import time
from dataclasses import dataclass
from uuid import UUID, uuid5

from .media_protocol import Audio, FRAME_BYTES, MediaFault, Ping, SAMPLE_RATE, UPSTREAM_MESSAGE_BYTES, pcm_bytes


NON_SPEECH_TAG = re.compile(r"\[(?:click(?:ing)?|background noise|noise|static|silence)\s*(?:\]|\Z)", re.I)
LEADING_DELIMITER = re.compile(r"^\s*(?:[,.;:!?…]+(?=\s|\Z)\s*)+")


def spoken_text(text):
    # Project assembled text without touching the raw deltas used to align audio.
    parts = NON_SPEECH_TAG.split(text)
    if len(parts) > 1:
        words = []
        for part in parts:
            part = part.strip()
            if part:
                if words and part[0] not in ",.;:!?…":
                    words.append(" ")
                words.append(part)
        text = "".join(words)
    return LEADING_DELIMITER.sub("", text) if text.strip() else ""


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", value):
        raise MediaFault("Voice item unavailable")
    return value


@dataclass
class Item:
    key: str
    turn_id: UUID
    speaker: str
    start_ms: int
    response: str | None
    text: str = ""
    sent: int = 0
    audio_done: bool = False
    completed: bool = False
    played: bool = False
    stopped: bool = False
    truncated: bool = False
    stopped_at: float = 0
    played_samples: int | None = None
    final: bool = False
    version: int = 0
    previous: dict | None = None
    last_caption: str = ""

    def public(self):
        text = spoken_text(self.text) if self.speaker == "student" or self.played else ""
        delivery = ("captured" if self.speaker == "student" else "played" if self.played
                    else "partial" if self.stopped else "unverified")
        return {"id": str(self.turn_id), "speaker": self.speaker, "start_ms": self.start_ms,
                "end_ms": None, "text": text, "delivery": delivery, "interrupted": self.stopped,
                "finality": "final" if self.final or self.stopped else "provisional",
                "verified_prefix_chars": len(text)}


class Stream:
    def __init__(self, attempt_id, peer, emit, observe):
        self.attempt_id = attempt_id
        self.peer = peer
        self.emit = emit
        self.observe = observe
        self.created = time.monotonic()
        self.items = {}
        self.by_turn = {}
        self.seen = set()
        self.responses = set()
        self.cancelled = set()
        self.cancel_requests = {}
        self.trims = {}
        self.waiting_reply = False
        self.creating = False
        self.cancel_next = False
        self.detached = False
        self.sequence = 0
        self.last_clock = 0
        self.input_samples = 0
        self.rate_window = self.created
        self.frame_count = 0

    def item(self, key, speaker, response=None):
        key = identifier(key)
        if response is not None:
            response = identifier(response)
        if key not in self.items:
            if len(self.items) >= 256:
                raise MediaFault("Call limit reached")
            offset = max(self.last_clock + 1, int((time.monotonic() - self.created) * 1000))
            self.last_clock = offset
            item = Item(key, uuid5(self.attempt_id, key), speaker, offset, response)
            self.items[key] = self.by_turn[item.turn_id] = item
        item = self.items[key]
        if item.speaker != speaker or item.response != response:
            raise MediaFault("Voice item mismatch")
        return item

    async def caption(self, item, text):
        text = spoken_text(text)
        if text == item.last_caption:
            return
        await self.emit({"type": "caption", "turn_id": str(item.turn_id), "speaker": item.speaker,
                         "text": text, "start_ms": item.start_ms})
        item.last_caption = text

    async def publish(self, item, event_id, *, caption=True):
        turn = item.public()
        if item.speaker == "student" and item.text and not turn["text"] and item.previous is None:
            if caption:
                await self.caption(item, "")
            return
        if turn == item.previous:
            return
        item.version += 1
        self.observe(event_id, item.key, item.version, turn, {
            "response_id": item.response, "sent_samples": item.sent, "played_samples": item.played_samples,
            "generation_completed": item.completed and item.audio_done,
        })
        if caption:
            await self.caption(item, turn["text"])
        item.previous = turn

    async def cancel(self, response):
        if response in self.responses and response not in self.cancelled:
            self.cancelled.add(response)
            request = f"cancel-{response}"
            self.cancel_requests[request] = response
            await self.peer.send({"type": "response.cancel", "response_id": response, "event_id": request})

    async def reply_if_ready(self):
        if (self.waiting_reply and not self.creating and not self.detached and not self.responses and not self.trims
                and not any(item.stopped and not item.truncated for item in self.items.values())):
            self.waiting_reply = False
            self.creating = True
            await self.peer.send({"type": "response.create"})

    async def check_cutoffs(self):
        now = time.monotonic()
        for item in self.items.values():
            if item.stopped and not item.truncated and now - item.stopped_at > 1:
                await self.truncate(item, 0)
        if any(now - issued > 3 for issued in self.trims.values()):
            raise MediaFault("Could not reconcile interrupted speech")

    async def stop_pending(self, *, detach=False):
        self.waiting_reply = False
        if self.creating:
            self.cancel_next = True
        for response in self.responses.copy():
            await self.cancel(response)
        for item in self.items.values():
            if item.speaker != "patient" or item.played or item.truncated:
                continue
            if not item.stopped:
                item.stopped = True
                item.stopped_at = time.monotonic()
                await self.publish(item, f"stop-{item.key}")
                await self.emit({"type": "stop", "turn_id": str(item.turn_id)})
            if detach:
                await self.truncate(item, 0)

    async def truncate(self, item, samples):
        item.played = False
        item.stopped = item.truncated = True
        item.played_samples = samples
        await self.cancel(item.response)
        self.trims[item.key] = time.monotonic()
        if item.sent:
            await self.peer.send({"type": "conversation.item.truncate", "item_id": item.key,
                                  "content_index": 0, "audio_end_ms": samples * 1000 // SAMPLE_RATE})
        else:
            await self.peer.send({"type": "conversation.item.delete", "item_id": item.key})
        await self.publish(item, f"cutoff-{item.key}")

    async def microphone(self, frame):
        await self.peer.send({"type": "input_audio_buffer.append", "audio": frame.pcm})

    async def client(self, frame):
        now = time.monotonic()
        if now - self.rate_window >= 1:
            self.rate_window, self.frame_count = now, 0
        self.frame_count += 1
        if self.frame_count > 200:
            raise MediaFault("Media frame rate exceeded")
        if isinstance(frame, Ping):
            return await self.emit({"type": "pong"})
        if isinstance(frame, Audio):
            if frame.seq != self.sequence:
                raise MediaFault("Microphone sequence mismatch")
            samples = len(pcm_bytes(frame.pcm, FRAME_BYTES)) // 2
            self.input_samples += samples
            # A small jitter allowance accommodates chunked capture while bounding paid input.
            if self.input_samples > (time.monotonic() - self.created + 2) * SAMPLE_RATE:
                raise MediaFault("Microphone rate exceeded")
            self.sequence += 1
            return await self.microphone(frame)
        item = self.by_turn.get(frame.turn_id)
        if item is None or item.speaker != "patient" or frame.samples > item.sent:
            raise MediaFault("Unknown playback receipt")
        if frame.type == "cutoff":
            if not item.truncated and (not item.played or frame.samples < item.sent):
                await self.truncate(item, frame.samples)
            return
        if item.stopped:
            return
        if not item.completed or not item.audio_done or not item.sent or frame.samples != item.sent:
            raise MediaFault("Invalid playback receipt")
        item.played = True
        item.played_samples = frame.samples
        await self.publish(item, f"played-{item.key}")

    async def provider(self, event):
        kind = event["type"]
        event_id = identifier(event.get("event_id"))
        if event_id in self.seen:
            return
        if len(self.seen) >= 60_000:
            raise MediaFault("Call limit reached")
        self.seen.add(event_id)
        if kind == "error":
            # A tracked cancellation can cross the terminal event on the wire.
            response = self.cancel_requests.pop(event.get("error", {}).get("event_id"), None)
            if response and response not in self.responses:
                return
            raise MediaFault("Voice connection interrupted")
        if kind == "response.created":
            response = identifier(event["response"]["id"])
            self.creating = False
            self.responses.add(response)
            if self.detached or self.cancel_next:
                self.cancel_next = False
                await self.cancel(response)
        elif kind in {"conversation.item.truncated", "conversation.item.deleted"}:
            self.trims.pop(identifier(event["item_id"]), None)
            await self.reply_if_ready()
        elif kind == "response.output_item.added" and event["item"].get("role") == "assistant":
            item = self.item(event["item"]["id"], "patient", event["response_id"])
            item.stopped = item.response in self.cancelled
            if item.stopped:
                item.stopped_at = time.monotonic()
            await self.publish(item, event_id)
        elif kind in {"input_audio_buffer.speech_started", "input_audio_buffer.committed"}:
            item = self.item(event["item_id"], "student")
            if kind.endswith("speech_started"):
                await self.stop_pending()
            else:
                self.waiting_reply = True
                await self.reply_if_ready()
            await self.publish(item, event_id)
        elif kind == "conversation.item.input_audio_transcription.completed":
            item = self.item(event["item_id"], "student")
            await self.transcribed(item, event, event_id)
        elif kind in {"response.output_audio.delta", "response.output_audio.done",
                      "response.output_audio_transcript.done"}:
            if type(event.get("content_index")) is not int or event["content_index"] != 0:
                raise MediaFault("Unsupported audio item")
            item = self.item(event["item_id"], "patient", event["response_id"])
            if kind.endswith("transcript.done"):
                await self.transcribed(item, event, event_id)
            elif kind.endswith("audio.done"):
                item.audio_done = True
            elif not item.stopped:
                if item.audio_done or item.completed:
                    raise MediaFault("Invalid audio order")
                pcm = pcm_bytes(event.get("delta"), UPSTREAM_MESSAGE_BYTES)
                for pos in range(0, len(pcm), FRAME_BYTES):
                    chunk = pcm[pos:pos + FRAME_BYTES]
                    if await self.emit({"type": "audio", "turn_id": str(item.turn_id), "offset_samples": item.sent,
                                        "pcm": base64.b64encode(chunk).decode()}) is False:
                        break
                    item.sent += len(chunk) // 2
        elif kind == "response.done":
            response = identifier(event["response"]["id"])
            self.responses.discard(response)
            for item in self.items.values():
                if item.response != response:
                    continue
                item.completed = event["response"]["status"] == "completed"
                if item.completed and item.audio_done and not item.stopped and item.sent:
                    await self.emit({"type": "audio_end", "turn_id": str(item.turn_id), "samples": item.sent})
                elif not item.played and not item.stopped:
                    item.stopped = True
                    item.stopped_at = time.monotonic()
                    await self.emit({"type": "stop", "turn_id": str(item.turn_id)})
                await self.publish(item, event_id)
            await self.reply_if_ready()
        # Session echoes, partial transcript text, diagnostics and tool events stay private.

    async def transcribed(self, item, event, event_id):
        value = event.get("transcript")
        if not isinstance(value, str) or len(value) > 8_000:
            raise MediaFault("Transcript unavailable")
        item.text = value
        item.final = True
        await self.publish(item, event_id)
