"""Case records. Database constraints and ownership live in the Cases migration history."""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    draft_revision: Mapped[int]
    current_version_id: Mapped[UUID | None]


class DraftRevision(Base):
    __tablename__ = "draft_revisions"

    case_id: Mapped[UUID] = mapped_column(primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    draft: Mapped[dict] = mapped_column(JSONB)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    saved_by: Mapped[str]


class Published(Base):
    __tablename__ = "publications"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    case_id: Mapped[UUID]
    version_number: Mapped[int]
    draft_revision: Mapped[int]
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_by: Mapped[str]


class CharacterHead(Base):
    __tablename__ = "characters"

    owner_sub: Mapped[str | None]

    id: Mapped[UUID] = mapped_column(primary_key=True)
    revision: Mapped[int]


class CharacterRevision(Base):
    __tablename__ = "character_revisions"

    character_id: Mapped[UUID] = mapped_column(primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    document: Mapped[dict] = mapped_column(JSONB)


class PathHead(Base):
    __tablename__ = "paths"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    revision: Mapped[int]
    current_publication_id: Mapped[UUID | None]


class PathRevision(Base):
    __tablename__ = "path_revisions"

    path_id: Mapped[UUID] = mapped_column(primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    document: Mapped[dict] = mapped_column(JSONB)
    review_model_overrides: Mapped[dict[str, str] | None] = mapped_column(JSONB(none_as_null=True))
    saved_by: Mapped[str]


class PathPublication(Base):
    __tablename__ = "path_publications"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    path_id: Mapped[UUID]
    draft_revision: Mapped[int]
    version_number: Mapped[int]
    published_by: Mapped[str]
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    snapshot: Mapped[dict] = mapped_column(JSONB)
