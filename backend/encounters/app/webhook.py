"""Authenticate raw ElevenLabs callbacks and reduce native envelopes to transcript evidence."""
import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from typing import Annotated, Literal

from avelius_contracts.access import SafeError
from avelius_contracts.models import Offset
from pydantic import BaseModel, Field, ValidationError, model_validator

from .reconciliation import Observation


def authenticate(raw: bytes, signature: str | None, now: int):
    secret = os.environ.get("WEBHOOK_SECRET")
    if signature and secret:
        components = [part.strip().partition("=") for part in signature.split(",")]
        stamps = [value for key, _, value in components if key == "t"]
        if len(stamps) == 1 and stamps[0].isascii() and stamps[0].isdigit() and len(stamps[0]) <= 12:
            stamp = stamps[0]
            if abs(now - int(stamp)) <= 300:
                digest = hmac.new(secret.encode(), stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
                if any(value.isascii() and hmac.compare_digest(digest, value)
                       for key, _, value in components if key == "v0"):
                    return
    raise SafeError(401, "invalid_signature", "Webhook authentication failed.")


class Entry(BaseModel):
    role: Literal["user", "agent"]
    message: Annotated[str, Field(max_length=16000)] | None
    time_in_call_secs: Annotated[int, Field(strict=True, ge=0, le=86400)]
    interrupted: bool = False


Key = Annotated[str, Field(min_length=1, max_length=256)]


class FixtureEvidence(BaseModel):
    revision: Offset
    turn_keys: list[Key | None]
    played_prefixes: list[str | None]


class Conversation(BaseModel):
    conversation_id: Key
    transcript: Annotated[list[Entry], Field(max_length=4096)]
    avelius_fixture: FixtureEvidence | None = None

    @model_validator(mode="after")
    def aligned_fixture(self):
        if self.avelius_fixture:
            if os.getenv("ADAPTER_MODE") != "fixture":
                raise ValueError("Fixture data requires fixture mode")
            f = self.avelius_fixture
            if len(f.turn_keys) != len(self.transcript) or len(f.played_prefixes) != len(self.transcript):
                raise ValueError("Misaligned fixture evidence")
            keys = [k for k in f.turn_keys if k is not None]
            if len(keys) != len(set(keys)):
                raise ValueError("Duplicate fixture key")
        return self


class Callback(BaseModel):
    type: Literal["post_call_transcription"]
    event_id: Key | None = None
    event_timestamp: Offset
    data: Conversation


@dataclass(frozen=True)
class Final:
    conversation_id: str
    revision: int | None
    entries: list[Observation]
    digest: str
    receipt: str


def normalize(data: Conversation, event_id: str | None = None) -> Final:
    fixture = data.avelius_fixture
    revision = fixture.revision if fixture else None
    entries = []
    for i, entry in enumerate(data.transcript):
        if not entry.message:  # Tool-only entries contain no spoken words.
            continue
        entries.append(Observation("student" if entry.role == "user" else "patient",
                                   entry.time_in_call_secs * 1000, entry.message,
                                   fixture.turn_keys[i] if fixture else None, revision or 0, "final",
                                   interrupted=entry.interrupted,
                                   played_prefix=fixture.played_prefixes[i] if fixture else None))
    # Hash only normalized content. Retries can change timestamps or carry new diagnostics.
    content = ["post_call_transcription", data.conversation_id,
               [[e.speaker, e.key, e.start_ms, e.text, e.interrupted, e.played_prefix] for e in entries]]
    digest = hashlib.sha256(json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    if event_id:
        receipt = "id:" + hashlib.sha256(event_id.encode()).hexdigest()
    else:
        receipt = f"content:{revision}:{digest}"
    return Final(data.conversation_id, revision, entries, digest, receipt)


def parse(raw: bytes) -> Final:
    try:
        callback = Callback.model_validate_json(raw)
        return normalize(callback.data, callback.event_id)
    except ValidationError:
        raise SafeError(422, "invalid_callback", "Invalid transcript callback.") from None
