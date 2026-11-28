"""Local synthetic Realtime peer for the two authored integration tasks."""
import asyncio
import base64
from uuid import uuid4

from .media_protocol import MediaFault

MARA = (
    ("What does a typical week look like for you?", "Usually. On working mornings my shift changes and I lose track."),
    ("When you say usually, how many doses did you miss in the past seven days?", "I missed three doses this past week."),
    ("Your shifts change and you missed three doses last week. Did I get that right?", "Yes, that sums it up."),
)
LEYLA = (
    ("The clinic will call you after the visit to arrange a follow-up.", "I thought I was supposed to call them."),
    ("In your own words, what will happen after the appointment?", "They will call me to arrange the follow-up."),
)
EXAM = (
    ("What is on your mind about the follow-up?", "I am worried I might miss their call."),
    ("It sounds like waiting for the call worries you.", "Yes, that is what is bothering me."),
    ("Does that make sense?", "Yes, I understand."),
)


class FixturePeer:
    def __init__(self, binding):
        self.id = f"fixture-{uuid4()}"
        self.queue = asyncio.Queue(maxsize=128)
        self.card = binding.actor_card
        self.script = EXAM if binding.mode == "exam" else {1: MARA, 2: LEYLA}.get(binding.case_id.int, ())
        self.index = sum(t["speaker"] == "student" for t in getattr(binding, "playback_history", []))
        self.configured = False
        self.emit("session.created", session={"id": self.id, "model": "fixture"})

    def emit(self, kind, **data):
        try:
            self.queue.put_nowait({"type": kind, "event_id": str(uuid4()), **data})
        except asyncio.QueueFull:
            raise MediaFault("Voice connection interrupted") from None

    async def receive(self):
        return await self.queue.get()

    def patient(self, i, text):
        response = f"r_{i}"
        item = f"p_{i}"
        common = {"item_id": item, "response_id": response, "content_index": 0}
        self.emit("response.created", response={"id": response})
        self.emit("response.output_item.added", response_id=response, item={"id": item, "role": "assistant"})
        self.emit("response.output_audio.delta", **common, delta=base64.b64encode(bytes(960)).decode())
        self.emit("response.output_audio_transcript.done", **common, transcript=text)
        self.emit("response.output_audio.done", **common)
        self.emit("response.done", response={"id": response, "status": "completed"})

    async def send(self, event):
        kind = event["type"]
        if kind == "session.update":
            if self.configured:
                raise MediaFault("Duplicate private configuration")
            self.configured = True
            self.emit("session.updated", session={"id": self.id, "model": "fixture", **event["session"]})
        elif kind == "conversation.item.create":
            self.emit("conversation.item.done", item={"id": event["item"]["id"]})
        elif kind == "response.create":
            self.patient(self.index, self.script[self.index - 1][1] if self.index else self.card["opening"])
        elif kind in {"conversation.item.truncate", "conversation.item.delete"}:
            ack = "conversation.item.truncated" if kind.endswith("truncate") else "conversation.item.deleted"
            self.emit(ack, item_id=event["item_id"])
        elif kind == "input_audio_buffer.append" and self.index < len(self.script):
            student, _ = self.script[self.index]
            self.index += 1
            item = f"s_{self.index}"
            self.emit("input_audio_buffer.speech_started", item_id=item)
            self.emit("input_audio_buffer.committed", item_id=item)
            self.emit("conversation.item.input_audio_transcription.completed", item_id=item, transcript=student)
