"""Version-two storage is isolated from single-case attempts and their worker queue."""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, false, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


def path_attempt_fk():
    return ForeignKey("path_attempts.id", ondelete="CASCADE")


class PathAttempt(Base):
    __tablename__ = "path_attempts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_sub: Mapped[str]
    start_key: Mapped[UUID]
    path_id: Mapped[UUID]
    step_id: Mapped[UUID]
    publication_id: Mapped[UUID | None]
    draft_revision: Mapped[int]
    mode: Mapped[str]
    pin: Mapped[dict]
    parent_attempt_id: Mapped[UUID | None] = mapped_column(path_attempt_fk())
    parent_revision: Mapped[int | None]
    moment_id: Mapped[UUID | None]
    checkpoint_turn_id: Mapped[UUID | None]
    replay_history: Mapped[list] = mapped_column(JSONB, default=list)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    started_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]
    last_activity_at: Mapped[datetime] = mapped_column(server_default=func.now())
    phase: Mapped[str] = mapped_column(default="joining")
    outcome: Mapped[str | None]
    closure: Mapped[str] = mapped_column(default="not_opened")
    transcript_status: Mapped[str] = mapped_column(default="pending")
    transcript_revision: Mapped[int] = mapped_column(default=0)
    review_status: Mapped[str] = mapped_column(default="not_started")
    review_reason: Mapped[str | None]
    observation_calls: Mapped[int] = mapped_column(default=0)

    ticket_nonce: Mapped[UUID | None]
    ticket_expires_at: Mapped[datetime | None]
    binding_intent_at: Mapped[datetime | None]
    provider_id: Mapped[str | None]
    media_epoch: Mapped[int] = mapped_column(default=0)
    detached: Mapped[bool] = mapped_column(default=False)
    live_progress: Mapped[bool] = mapped_column(default=False)
    auto_completed: Mapped[bool] = mapped_column(default=False)


class StreamItem(Base):
    __tablename__ = "stream_items"
    attempt_id: Mapped[UUID] = mapped_column(path_attempt_fk(), primary_key=True)
    item_key: Mapped[str] = mapped_column(primary_key=True)
    state: Mapped[dict]


class StreamReceipt(Base):
    __tablename__ = "stream_receipts"
    attempt_id: Mapped[UUID] = mapped_column(path_attempt_fk(), primary_key=True)
    event_key: Mapped[str] = mapped_column(primary_key=True)


class TranscriptSnapshot(Base):
    __tablename__ = "path_transcripts"
    attempt_id: Mapped[UUID] = mapped_column(path_attempt_fk(), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    turns: Mapped[list] = mapped_column(JSONB)


class PathReview(Base):
    __tablename__ = "path_reviews"
    attempt_id: Mapped[UUID] = mapped_column(path_attempt_fk(), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[dict]
    recap_verified: Mapped[bool] = mapped_column(server_default=false())


class PathObservation(Base):
    __tablename__ = "path_observations"
    attempt_id: Mapped[UUID] = mapped_column(path_attempt_fk(), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[dict]


class PathJob(Base):
    __tablename__ = "path_jobs"
    attempt_id: Mapped[UUID] = mapped_column(path_attempt_fk(), primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    run_after: Mapped[datetime]
    tries: Mapped[int] = mapped_column(default=0)
    lease_id: Mapped[UUID | None]
    lease_until: Mapped[datetime | None]


class PathWorkerState(Base):
    __tablename__ = "path_worker_state"
    key: Mapped[str] = mapped_column(primary_key=True)
    updated_at: Mapped[datetime]
    count: Mapped[int] = mapped_column(default=0)
