"""Version one wire models imported independently by each service."""
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Text = Annotated[str, Field(max_length=4000)]
Offset = Annotated[int, Field(ge=0, strict=True)]
Positive = Annotated[int, Field(ge=1, strict=True)]
PresetKey = Literal["reserved", "talkative"]


class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Lesson(Wire):
    title: Text
    task: Text
    course_label: Text | None
    student_brief: Text
    estimated_minutes: Offset


class Patient(Wire):
    name: Text
    age_years: Annotated[int, Field(ge=0, le=130, strict=True)]
    portrait_key: Text


class Preset(Wire):
    key: PresetKey
    voice_key: Text
    style: Text
    opening: Text
    opening_fact_ids: list[UUID]
    private_concern_fact_id: UUID | None
    reluctance: Text | None


class Fact(Wire):
    id: UUID
    label: Text
    truth: Text
    knowledge: Literal["known", "uncertain", "not_known"]
    patient_wording: Text
    uncertainty_note: Text | None


class Rule(Wire):
    id: UUID
    fact_id: UUID
    stage: Literal["opening", "explore", "context", "close"]
    mode: Literal["opening", "when_asked", "sensitive"]
    initial_response: Text | None
    suitable_approaches: list[Text]
    boundaries: list[Text]
    objective_id: UUID | None


class Objective(Wire):
    id: UUID
    public_focus: Text
    demonstrated: Text
    partly_demonstrated: Text
    fact_ids: list[UUID]


class CaseContent(Wire):
    schema_version: Literal[1]
    language: Literal["en"]
    lesson: Lesson
    patient: Patient
    facts: list[Fact]
    rules: list[Rule]
    objectives: list[Objective]
    missing_detail_reply: Text


class Draft(CaseContent):
    presets: list[Preset]
    active_preset: PresetKey


class Bundle(CaseContent):
    case_id: UUID
    draft_revision: Positive
    version_id: UUID | None
    version_number: Positive | None
    selected_preset: Preset

    @model_validator(mode="after")
    def consistent_version(self):
        if (self.version_id is None) != (self.version_number is None):
            raise ValueError("Publication identifiers must agree")
        return self


class Resolve(Wire):
    expected_version_id: UUID | None = None
    draft_revision: Positive | None = None

    @model_validator(mode="after")
    def one_selector(self):
        if len(self.model_fields_set) != 1 or (self.expected_version_id is None) == (self.draft_revision is None):
            raise ValueError("Provide one publication or draft selector")
        return self


class Focus(Wire):
    id: UUID
    public_focus: Text


class Objectives(Wire):
    objectives: list[Focus]


class PublicPatient(Wire):
    name: Text
    age_years: Offset
    portrait_url: Text


class Brief(Wire):
    case_id: UUID
    version_id: UUID
    version_number: Positive
    course_label: Text | None
    title: Text
    task: Text
    student_brief: Text
    estimated_minutes: Positive
    language: Literal["en"]
    patient: PublicPatient
    focus: list[Text]


class Publication(Wire):
    case_id: UUID
    version_id: UUID
    version_number: Positive
    draft_revision: Positive
    published_at: datetime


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


class WebRTC(Wire):
    transport: Literal["webrtc"]
    conversation_token: str
    expires_at: datetime


class WebSocket(Wire):
    transport: Literal["websocket"]
    signed_url: str
    expires_at: datetime


Join = Annotated[WebRTC | WebSocket, Field(discriminator="transport")]


class TurnUpdate(Wire):
    source_turn_key: Text
    update_no: Offset
    speaker: Literal["student", "patient"]
    start_ms: Offset
    text: Text
    interrupted: bool


class Playback(Wire):
    source_turn_key: Text
    played_through_ms: Offset
    interrupted: bool


class Event(Wire):
    event_id: UUID
    at_ms: Offset


class Liveness(Event):
    type: Literal["connected", "heartbeat"]
    data: Wire


class UpdateEvent(Event):
    type: Literal["turn_update"]
    data: TurnUpdate


class PlaybackEvent(Event):
    type: Literal["playback"]
    data: Playback


ClientEvent = Annotated[Liveness | UpdateEvent | PlaybackEvent, Field(discriminator="type")]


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


class DisclosureEvent(Wire):
    id: UUID
    fact_id: UUID
    state: Literal["permitted", "revealed"]
    trigger_turn_id: UUID | None
    patient_turn_id: UUID | None
    at_ms: Offset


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


class Stats(Wire):
    version_id: UUID
    attempt_count: Offset
    in_progress: Offset
    ended_by_student: Offset
    interrupted: Offset
    failed_to_start: Offset
    objectives: list[Coverage]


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
