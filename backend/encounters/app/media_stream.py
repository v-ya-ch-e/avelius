"""Translate private provider events and device playout into bounded, public turns."""
import base64
import re
import time
from dataclasses import dataclass
from uuid import UUID, uuid5

from .media_protocol import Audio, FRAME_BYTES, MediaFault, Ping, SAMPLE_RATE, UPSTREAM_MESSAGE_BYTES, pcm_bytes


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
    played_samples: int | None = None
    final: bool = False
    version: int = 0
    previous: dict | None = None

    def public(self):
        text = self.text if self.speaker == "student" or self.played else ""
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

    async def publish(self, item, event_id):
        turn = item.public()
        if turn == item.previous:
            return
        item.version += 1
        self.observe(event_id, item.key, item.version, turn, {
            "response_id": item.response, "sent_samples": item.sent, "played_samples": item.played_samples,
            "generation_completed": item.completed and item.audio_done,
        })
        if turn["text"] and (not item.previous or turn["text"] != item.previous["text"]):
            await self.emit({"type": "caption", "turn_id": turn["id"],
                             "speaker": item.speaker, "text": turn["text"]})
        item.previous = turn

    async def cancel(self, response):
        if response in self.responses and response not in self.cancelled:
            self.cancelled.add(response)
            await self.peer.send({"type": "response.cancel", "response_id": response})

    async def stop_pending(self, *, detach=False):
        for response in self.responses.copy():
            await self.cancel(response)
        for item in self.items.values():
            if item.speaker != "patient" or item.played or item.truncated:
                continue
            if not item.stopped:
                item.stopped = True
                await self.publish(item, f"stop-{item.key}")
                await self.emit({"type": "stop", "turn_id": str(item.turn_id)})
            if detach:
                await self.truncate(item, 0)

    async def truncate(self, item, samples):
        item.played = False
        item.stopped = item.truncated = True
        item.played_samples = samples
        await self.cancel(item.response)
        if item.sent:
            await self.peer.send({"type": "conversation.item.truncate", "item_id": item.key,
                                  "content_index": 0, "audio_end_ms": samples * 1000 // SAMPLE_RATE})
        await self.publish(item, f"cutoff-{item.key}")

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
            return await self.peer.send({"type": "input_audio_buffer.append", "audio": frame.pcm})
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
            raise MediaFault("Voice connection interrupted")
        if kind == "response.created":
            response = identifier(event["response"]["id"])
            self.responses.add(response)
            if self.detached:
                await self.cancel(response)
        elif kind == "response.output_item.added" and event["item"].get("role") == "assistant":
            item = self.item(event["item"]["id"], "patient", event["response_id"])
            item.stopped = item.response in self.cancelled
            await self.publish(item, event_id)
        elif kind in {"input_audio_buffer.speech_started", "input_audio_buffer.committed"}:
            item = self.item(event["item_id"], "student")
            if kind.endswith("speech_started"):
                await self.stop_pending()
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
                    await self.emit({"type": "audio", "turn_id": str(item.turn_id), "offset_samples": item.sent,
                                     "pcm": base64.b64encode(chunk).decode()})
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
                    await self.emit({"type": "stop", "turn_id": str(item.turn_id)})
                await self.publish(item, event_id)
        # Session echoes, partial transcript text, diagnostics and tool events stay private.

    async def transcribed(self, item, event, event_id):
        value = event.get("transcript")
        if not isinstance(value, str) or len(value) > 8_000:
            raise MediaFault("Transcript unavailable")
        item.text = value
        item.final = True
        await self.publish(item, event_id)
