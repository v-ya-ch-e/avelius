"""SQLAlchemy mappings for the Encounters schema. PostgreSQL invariants live in Alembic."""
from datetime import UTC, datetime
from uuid import UUID, uuid4

from avelius_contracts.models import Attempt as AttemptDTO, Bundle, Review as ReviewDTO
from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, validates


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), dict: JSONB}


def attempt_fk():
    return ForeignKey("attempts.id", ondelete="CASCADE")


class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_sub: Mapped[str]
    start_key: Mapped[UUID]
    case_id: Mapped[UUID]
    draft_revision: Mapped[int]
    version_id: Mapped[UUID | None]
    is_preview: Mapped[bool]
    bundle: Mapped[dict]
    phase: Mapped[str] = mapped_column(default="joining")
    outcome: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    started_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]
    last_activity_at: Mapped[datetime] = mapped_column(server_default=func.now())
    provider_conversation_id: Mapped[str | None]
    join_intent_at: Mapped[datetime | None]
    join_client: Mapped[str | None]
    reconnect_attempted: Mapped[bool] = mapped_column(default=False)
    join_secret_enc: Mapped[bytes | None]
    join_expires_at: Mapped[datetime | None]
    closure: Mapped[str] = mapped_column(default="not_opened")
    transcript_status: Mapped[str] = mapped_column(default="pending")
    transcript_revision: Mapped[int] = mapped_column(default=0)
    review_status: Mapped[str] = mapped_column(default="not_started")
    review_reason: Mapped[str | None]
    final_source_revision: Mapped[int | None]
    final_digest: Mapped[str | None]
    transcript_has_gaps: Mapped[bool] = mapped_column(default=False)
    pending_playback: Mapped[dict] = mapped_column(default=dict)

    @validates("bundle")
    def validate_bundle(self, key, value):
        return Bundle.model_validate(value).model_dump(mode="json")


    def public(self, now: datetime | None = None) -> dict:
        end = self.ended_at or now or datetime.now(UTC)
        duration = (end - self.started_at).total_seconds() if self.started_at else 0
        fields = {key: getattr(self, key) for key in (
            "id", "case_id", "version_id", "is_preview", "created_at", "started_at", "ended_at",
            "phase", "outcome", "transcript_status", "transcript_revision", "review_status", "review_reason"
        )}
        if self.is_preview:
            fields["draft_revision"] = self.draft_revision
        return AttemptDTO(**fields, version_number=self.bundle["version_number"],
                          preset_key=self.bundle["selected_preset"]["key"], patient_name=self.bundle["patient"]["name"],
                          duration_ms=max(0, int(duration * 1000))).model_dump(mode="json", exclude_unset=True)


class Turn(Base):
    __tablename__ = "turns"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(attempt_fk())
    speaker: Mapped[str]
    start_ms: Mapped[int]
    end_ms: Mapped[int | None]
    text: Mapped[str]
    finality: Mapped[str]
    delivery: Mapped[str]
    interrupted: Mapped[bool] = mapped_column(default=False)
    played_through_ms: Mapped[int | None]
    verified_prefix_chars: Mapped[int] = mapped_column(default=0)
    source_keys: Mapped[dict] = mapped_column(default=dict)
    source_revision: Mapped[int] = mapped_column(default=0)
    # Per-source update numbers and alignment metadata needed through a worker restart.
    source_state: Mapped[dict] = mapped_column(default=dict)


class DisclosureEvent(Base):
    __tablename__ = "disclosure_events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(attempt_fk())
    fact_id: Mapped[UUID]
    state: Mapped[str]
    trigger_turn_id: Mapped[UUID | None]
    patient_turn_id: Mapped[UUID | None]
    at_ms: Mapped[int]


class EventReceipt(Base):
    __tablename__ = "event_receipts"

    attempt_id: Mapped[UUID] = mapped_column(attempt_fk(), primary_key=True)
    source: Mapped[str] = mapped_column(primary_key=True)
    event_key: Mapped[str] = mapped_column(primary_key=True)
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Review(Base):
    __tablename__ = "reviews"

    attempt_id: Mapped[UUID] = mapped_column(attempt_fk(), primary_key=True)
    transcript_revision: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[dict]
    generated_at: Mapped[datetime] = mapped_column(server_default=func.now())

    @validates("content")
    def validate_review(self, key, value):
        return ReviewDTO.model_validate(value).model_dump(mode="json")


class Job(Base):
    __tablename__ = "jobs"

    attempt_id: Mapped[UUID] = mapped_column(attempt_fk(), primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    run_after: Mapped[datetime]
    tries: Mapped[int] = mapped_column(default=0)
    lease_id: Mapped[UUID | None]
    lease_until: Mapped[datetime | None]
