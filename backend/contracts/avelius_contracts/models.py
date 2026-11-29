"""Shared transcript, review and error models plus historical attempt reads."""
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Text = Annotated[str, Field(max_length=4000)]
Offset = Annotated[int, Field(ge=0, strict=True)]
Positive = Annotated[int, Field(ge=1, strict=True)]
PresetKey = Literal["reserved", "talkative"]


class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AttemptTimestamps(Wire):
    created_at: datetime
    started_at: datetime | None
    ended_at: datetime | None

    @field_validator("created_at", "started_at", "ended_at")
    @classmethod
    def normalize_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


class Attempt(AttemptTimestamps):
    id: UUID
    case_id: UUID
    version_id: UUID | None
    version_number: Positive | None
    preset_key: PresetKey
    patient_name: Text
    is_preview: bool
    draft_revision: Positive | None = None
    duration_ms: Offset
    phase: Literal["joining", "active", "ended"]
    outcome: Literal["ended_by_student", "interrupted", "failed_to_start"] | None
    transcript_status: Literal["pending", "complete", "partial", "unavailable"]
    transcript_revision: Offset
    review_status: Literal["not_started", "preparing", "available", "failed", "unavailable"]
    review_reason: Text | None


class Turn(Wire):
    id: UUID
    speaker: Literal["student", "patient"]
    start_ms: Offset
    end_ms: Offset | None
    text: str
    finality: Literal["provisional", "final"]
    interrupted: bool
    delivery: Literal["captured", "played", "partial", "unverified"]
    verified_prefix_chars: Offset


class Evidence(Wire):
    turn_id: UUID
    quote: Text


class Result(Wire):
    objective_id: UUID
    label: Text
    status: Literal["demonstrated", "partly_demonstrated", "not_observed", "cannot_assess"]
    explanation: Text
    evidence: list[Evidence]
    limitation: Text | None


class Moment(Wire):
    id: UUID
    at_ms: Offset
    type: Literal["useful_question", "clarification", "disclosure", "interruption", "missed_follow_up"]
    title: Text
    explanation: Text
    turn_ids: list[UUID]
    excerpt: Evidence
    objective_id: UUID | None


class Review(Wire):
    transcript_revision: Offset
    summary: Text
    summary_evidence: list[Evidence]
    objectives: list[Result]
    moments: Annotated[list[Moment], Field(max_length=5)]


class Coverage(Wire):
    objective_id: UUID
    label: Text
    demonstrated: Offset
    assessable: Offset
    cannot_assess: Offset
    awaiting_or_failed_review: Offset


class FieldError(Wire):
    path: str
    code: str
    message: str


class Error(Wire):
    code: str
    message: str
    fields: list[FieldError]
    current_revision: Offset | None = None


class ErrorEnvelope(Wire):
    error: Error
