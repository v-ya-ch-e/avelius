"""Server-only contracts. A provider's acknowledgement alone is not proof of playback."""
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from avelius_contracts.models import Bundle, Join, Objective
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class Issued:
    conversation_id: str
    join: Join


@dataclass(frozen=True)
class AssessableTurn:
    id: UUID
    speaker: Literal["student", "patient"]
    start_ms: int
    text: str  # Exact verified prefix, in Unicode code points.


@dataclass(frozen=True)
class ReviewInput:
    attempt_id: UUID
    revision: int
    objectives: Sequence[Objective]
    turns: Sequence[AssessableTurn]


class VoiceAdapter(Protocol):
    def issue(self, attempt_id: UUID, bundle: Bundle, client: str) -> Issued: ...
    def resume(self, conversation_id: str, client: str) -> Issued | None: ...
    def fetch_transcript(self, conversation_id: str) -> dict | None: ...
    def close(self, conversation_id: str) -> bool: ...
    def check_retention(self, days: int) -> bool: ...
    def playback_prefix(self, conversation_id: str, turn_key: str, played_ms: int) -> str | None: ...


# External operations run before this callback. Apply is invoked inside the fenced transaction.
Apply = Callable[[Session], None]


class JobHandler(Protocol):
    def __call__(self, attempt_id: UUID, revision: int, now: datetime) -> Apply: ...


class TurnRequest(Protocol):
    conversation_id: str
    source_turn_key: str
    source_revision: int
    student_text: str


class TurnHandler(Protocol):
    """Authenticate the adapter first. The only synthesis input returned is approved text."""

    def __call__(self, request: TurnRequest) -> str: ...
