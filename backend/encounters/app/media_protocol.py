"""The entire untrusted input vocabulary for an Avelius v2 media socket."""
import base64
import binascii
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

PROTOCOL = "avelius.media.v2"
SAMPLE_RATE = 24_000
FRAME_BYTES = 4_800
CLIENT_MESSAGE_BYTES = 8_192
UPSTREAM_MESSAGE_BYTES = 1_048_576
SEND_TIMEOUT = 2
IDLE_TIMEOUT = 30
ADMISSION_TIMEOUT = 5


class MediaFault(Exception):
    """Safe local error with no copy of a frame or private upstream response."""


class Frame(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Admit(Frame):
    type: Literal["admit"]
    ticket: str = Field(min_length=16, max_length=256, repr=False)


class Audio(Frame):
    type: Literal["audio"]
    seq: int = Field(ge=0, le=2**31 - 1)
    pcm: str = Field(max_length=6_400, repr=False)


class Receipt(Frame):
    type: Literal["played", "cutoff"]
    turn_id: UUID
    samples: int = Field(ge=0, le=SAMPLE_RATE * 3600)


class Ping(Frame):
    type: Literal["ping"]


_CONNECTED = TypeAdapter(Annotated[Audio | Receipt | Ping, Field(discriminator="type")])


def parse_frame(payload: str, *, admitting: bool = False):
    if not isinstance(payload, str) or len(payload.encode()) > CLIENT_MESSAGE_BYTES:
        raise MediaFault("Invalid media frame")
    try:
        if admitting:
            return Admit.model_validate_json(payload)
        frame = _CONNECTED.validate_json(payload)
    except ValidationError:
        raise MediaFault("Invalid media frame") from None
    if isinstance(frame, Audio):
        pcm_bytes(frame.pcm, FRAME_BYTES)
    return frame


def pcm_bytes(encoded: str, limit: int) -> bytes:
    try:
        pcm = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise MediaFault("Invalid audio") from None
    if not 0 < len(pcm) <= limit or len(pcm) % 2:
        raise MediaFault("Invalid audio")
    return pcm
