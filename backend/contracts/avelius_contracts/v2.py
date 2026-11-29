"""Version two path, encounter and evidence projections."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from . import models as v1
from .models import Offset, Positive, Wire

Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
ReviewModel = Annotated[str, StringConstraints(max_length=140, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")]
Difficulty = Literal["introductory", "intermediate", "challenging"]
VoiceKey = Literal["maya", "lina", "alex"]
VOICE_CATALOGUE = {"maya": "coral", "lina": "sage", "alex": "ash"}


class Character(Wire):
    id: UUID
    revision: Positive
    name: Label
    portrait_key: Label
    voice_key: VoiceKey
    attitude: Literal["open", "curious", "reserved", "concerned", "distracted"]
    default_difficulty: Difficulty
    delivery: Line


class ActorFact(Wire):
    id: UUID
    knowledge: Literal["known", "uncertain", "not_known"]
    patient_wording: Line
    disclosure: Literal["opening", "when_asked", "sensitive"]
    approaches: Annotated[list[Line], Field(max_length=12)]
    boundaries: Annotated[list[Line], Field(max_length=12)]


class AuthoredFact(ActorFact):
    clinician_truth: Line


class Reaction(Wire):
    id: UUID
    trigger: Line
    response: Line


class CaseSource(Wire):
    id: UUID
    revision: Positive
    public_situation: Line
    opening: Line
    situation: Line
    facts: Annotated[list[AuthoredFact], Field(max_length=48)]
    reactions: Annotated[list[Reaction], Field(max_length=24)]
    missing_detail_reply: Line
    # An identity intrinsic to a case can constrain reassignment.
    required_patient_name: Label | None = None


class Objective(Wire):
    id: UUID
    public_focus: Label
    demonstrated: Line
    partly_demonstrated: Line
    opportunity: Line
    fact_ids: Annotated[list[UUID], Field(max_length=48)]
    reaction_ids: Annotated[list[UUID], Field(max_length=24)]


# Compatibility for the two original cases saved before grouping was authored.
def default_clinical_area(fields):
    return {UUID(int=1): "Chronic disease care", UUID(int=2): "Follow-up care"}.get(fields.get("case_id"), "General practice")


class Step(Wire):
    id: UUID
    mode: Literal["practice", "exam"]
    title: Label
    topic: Label
    task: Line
    estimated_minutes: Annotated[int, Field(ge=1, le=120, strict=True)]
    case_id: UUID | None
    clinical_area: Label = Field(default_factory=default_clinical_area)
    lesson_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    character_id: UUID | None
    character_revision: Positive | None
    difficulty_override: Difficulty | None
    objectives: Annotated[list[Objective], Field(max_length=16)]
    review_model: ReviewModel | None = Field(default=None, exclude_if=lambda model: model is None)


class Lesson(Wire):
    id: UUID
    title: Label
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)] | None = Field(
        default=None, exclude_if=lambda value: value is None)


class PublishedLesson(Lesson):
    step_ids: Annotated[list[UUID], Field(max_length=32)]


class PathDraft(Wire):
    schema_version: Literal[2] = 2
    title: Label
    description: Annotated[str, Field(max_length=1000)] = ""
    cases: Annotated[list[CaseSource], Field(max_length=24)]
    steps: Annotated[list[Step], Field(max_length=32)]
    lessons: Annotated[list[Lesson], Field(max_length=32)] | None = Field(
        default=None, exclude_if=lambda value: value is None)


class SaveDraft(Wire):
    base_revision: Offset
    draft: PathDraft


class DraftView(Wire):
    path_id: UUID
    draft_revision: Positive
    draft: PathDraft
    current_publication_id: UUID | None
    checks: list[v1.FieldError]


class PathRow(Wire):
    path_id: UUID
    title: Label
    description: str
    practice_count: Offset
    exam_count: Offset
    status: Literal["draft", "published"]


class Catalogue(Wire):
    educator_id: str
    display_name: str
    current_path_id: UUID | None
    paths: list[PathRow]
    available_path_ids: list[UUID] = Field(default_factory=list)


class Publication(Wire):
    path_id: UUID
    publication_id: UUID
    version_number: Positive
    draft_revision: Positive
    published_at: datetime


class Publish(Wire):
    draft_revision: Positive


class Resolve(Wire):
    expected_publication_id: UUID


class BriefIdentity(Wire):
    topic: Label | None = None
    clinical_area: Label | None = None
    path_id: UUID
    step_id: UUID
    publication_id: UUID | None
    title: Label
    patient_name: Label
    portrait_key: Label
    estimated_minutes: Positive
    task: Line


class PracticeBrief(BriefIdentity):
    mode: Literal["practice"]
    situation: Line
    objectives: Annotated[list[Label], Field(max_length=16)]


UNKNOWN_PATIENT = "Unknown patient"


class ExamBrief(BriefIdentity):
    mode: Literal["exam"]
    task: Literal["Begin a conversation with the assigned patient."]


Brief = Annotated[PracticeBrief | ExamBrief, Field(discriminator="mode")]


class PublicPath(Wire):
    path_id: UUID
    publication_id: UUID | None
    title: Label
    steps: list[Brief]


class CourseProjection(PublicPath):
    lessons: list[PublishedLesson]


class ActorCard(Wire):
    language: Literal["en"] = "en"
    name: Label
    voice: Literal["coral", "sage", "ash"]
    attitude: Label
    difficulty: Difficulty
    delivery: Line
    opening: Line
    situation: Line
    facts: list[ActorFact]
    reactions: list[Reaction]
    missing_detail_reply: Line


class Assessment(Wire):
    objectives: list[Objective]
    case_context: Annotated[list[Annotated[str, Field(min_length=1, max_length=4001)]], Field(max_length=72)]


class Bundle(Wire):
    schema_version: Literal[2]
    path_id: UUID
    publication_id: UUID | None
    step_id: UUID
    draft_revision: Positive
    case_id: UUID
    case_revision: Positive
    character_id: UUID
    character_revision: Positive
    brief: Brief
    actor: ActorCard
    assessment: Assessment
    provider_config_version: Label
    reviewer_policy_version: Label

    @model_validator(mode="after")
    def matching_brief(self):
        if (self.path_id, self.step_id, self.publication_id) != (
            self.brief.path_id, self.brief.step_id, self.brief.publication_id
        ) or self.brief.patient_name != self.actor.name:
            raise ValueError("Inconsistent assignment")
        return self


class Start(Wire):
    path_id: UUID
    step_id: UUID
    expected_publication_id: UUID


class Join(Wire):
    transport: Literal["avelius.media.v2"]
    media_path: Annotated[str, Field(pattern=r"^/v2/attempts/[a-f0-9-]{36}/media$")]
    ticket: Annotated[str, Field(min_length=16, max_length=512)]
    expires_at: datetime


class End(Wire):
    reason: Literal["ended_by_student", "interrupted"]


class Replay(Wire):
    moment_id: UUID
    expected_revision: Positive


class Attempt(v1.AttemptTimestamps):
    id: UUID
    path_id: UUID
    step_id: UUID
    publication_id: UUID | None
    draft_revision: Positive
    parent_attempt_id: UUID | None
    mode: Literal["practice", "exam", "preview", "replay"]
    patient_name: Label
    duration_ms: Offset
    phase: Literal["joining", "active", "ended"]
    outcome: Literal["ended_by_student", "objectives_completed", "interrupted", "failed_to_start"] | None
    closure: Literal["not_opened", "open", "closing", "confirmed", "unconfirmed"]
    transcript_status: Literal["pending", "complete", "partial", "unavailable"]
    transcript_revision: Offset
    review_status: Literal["not_started", "preparing", "available", "failed", "unavailable"]
    review_reason: Label | None


class Review(v1.Review):
    next_step: Line | None
    criteria: list[Objective]
    score_percent: Annotated[int, Field(ge=0, le=100, strict=True)] | None
    rating: Label | None
    demonstrated_count: Offset
    assessable_count: Offset


class ReviewRecap(Wire):
    transcript_revision: Offset
    summary: Line


class Detail(Wire):
    attempt: Attempt
    review: Review | None
    passed: bool | None = None
    recap: ReviewRecap | None = None


class Transcript(Wire):
    attempt_id: UUID
    revision: Offset
    turns: list[v1.Turn]


class StepActivity(Wire):
    completed: bool = False
    can_start: bool = False
    step_id: UUID
    started: Offset
    ended: Offset
    latest_attempt_id: UUID | None
    in_progress_attempt_id: UUID | None
    latest_finished_attempt_id: UUID | None
    interrupted: Offset
    failed_to_start: Offset


class Progress(Wire):
    path_id: UUID
    publication_id: UUID
    steps: list[StepActivity]


class Stats(Wire):
    path_id: UUID
    publication_id: UUID
    step_id: UUID
    attempt_count: Offset
    in_progress: Offset
    ended_by_student: Offset
    objectives_completed: Offset = 0
    interrupted: Offset
    failed_to_start: Offset
    objectives: list[v1.Coverage]


class EducatorPin(Wire):
    path_id: UUID
    step_id: UUID
    publication_id: UUID
    draft_revision: Positive
    case_id: UUID
    case_revision: Positive
    character_id: UUID
    character_revision: Positive
    provider_config_version: Label
    reviewer_policy_version: Label


class ActorDisclosure(Wire):
    turn_id: UUID
    fact_id: UUID | None
    state: Literal["observed", "permitted", "early", "uncertain"]
    trigger_turn_id: UUID | None


class StudioDetail(Detail):
    pin: EducatorPin
    disclosures: list[ActorDisclosure] = Field(default_factory=list)


class AttemptPage(Wire):
    items: list[Attempt]
    next_cursor: str | None


class ResultsStep(Wire):
    step_id: UUID
    title: Label
    mode: Literal["practice", "exam"]


ScorePercent = Annotated[int, Field(ge=0, le=100, strict=True)]


class StudentAttemptResult(Wire):
    id: UUID
    step_id: UUID
    phase: Literal["joining", "active", "ended"]
    outcome: Literal["ended_by_student", "objectives_completed", "interrupted", "failed_to_start"] | None
    review_status: Literal["not_started", "preparing", "available", "failed", "unavailable"]
    created_at: datetime
    score_percent: ScorePercent | None
    assessable_count: Offset | None
    objective_count: Offset | None
    passed: bool | None


class StudentResult(Wire):
    student_id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    display_name: Label | None
    attempt_count: Offset
    passed_step_count: Offset
    latest_attempt: StudentAttemptResult | None


class ResultsSummary(Wire):
    student_count: Offset
    active_student_count: Offset
    scored_attempt_count: Offset
    average_score_percent: ScorePercent | None


class StudentResults(Wire):
    path_id: UUID
    publication_id: UUID
    step_id: UUID | None
    steps: list[ResultsStep]
    summary: ResultsSummary
    items: list[StudentResult]
    next_cursor: str | None
