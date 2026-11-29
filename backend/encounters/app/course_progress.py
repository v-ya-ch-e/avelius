"""Preserve published step completion once its supporting attempt expires."""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base
from .models_v2 import PathAttempt, PathReview


class PathStepCompletion(Base):
    __tablename__ = "path_step_completions"

    owner_sub: Mapped[str] = mapped_column(primary_key=True)
    path_id: Mapped[UUID] = mapped_column(primary_key=True)
    publication_id: Mapped[UUID] = mapped_column(primary_key=True)
    step_id: Mapped[UUID] = mapped_column(primary_key=True)


def expired_step_ids(subject, path_id, publication_id):
    return select(PathStepCompletion.step_id).where(PathStepCompletion.owner_sub == subject,
        PathStepCompletion.path_id == path_id, PathStepCompletion.publication_id == publication_id)


def preserve_completions(session, attempt_ids, passing_review):
    # The caller holds attempt locks. Read the current review before the attempt and its evidence are deleted.
    completions = select(PathAttempt.owner_sub, PathAttempt.path_id, PathAttempt.publication_id, PathAttempt.step_id).join(
        PathReview, (PathReview.attempt_id == PathAttempt.id) & (PathReview.revision == PathAttempt.transcript_revision)
    ).where(PathAttempt.id.in_(attempt_ids), passing_review)
    statement = insert(PathStepCompletion).from_select(
        ["owner_sub", "path_id", "publication_id", "step_id"], completions
    ).on_conflict_do_nothing()
    session.execute(statement)
