"""Local expiry. Issuance requires provider-managed transcript expiry and disabled raw audio."""
import os
from datetime import timedelta

from sqlalchemy import delete, or_, select, update

from .attempts_v2 import _reviewed_original_passes
from .course_progress import preserve_completions
from .db import transaction, utcnow
from .models import Attempt
from .models_v2 import PathAttempt, PathWorkerState


def retention_days():
    days = int(os.getenv("AVELIUS_RETENTION_DAYS", "7"))
    if not 1 <= days <= 90:
        raise ValueError("Retention must be between one and ninety days")
    return days


def maintain(now=None):
    timestamp = now or utcnow()
    cutoff = timestamp - timedelta(days=retention_days())
    with transaction() as session:
        session.execute(update(Attempt).where(
            Attempt.join_secret_enc.is_not(None), Attempt.join_expires_at <= timestamp
        ).values(join_secret_enc=None))
        session.execute(delete(Attempt).where(
            Attempt.created_at <= cutoff))
        session.execute(update(PathAttempt).where(
            PathAttempt.ticket_nonce.is_not(None), PathAttempt.ticket_expires_at <= timestamp
        ).values(ticket_nonce=None, ticket_expires_at=None))
        expired = list(session.scalars(select(PathAttempt.id).where(PathAttempt.created_at <= cutoff)
                                       .order_by(PathAttempt.id).limit(500).with_for_update()))
        if expired:
            preserve_completions(session, expired, _reviewed_original_passes())
            session.execute(delete(PathAttempt).where(PathAttempt.id.in_(expired)))
        session.execute(delete(PathWorkerState).where(
            or_(PathWorkerState.key.like("voice-issuance:%"), PathWorkerState.key.like("responses:%")),
            PathWorkerState.updated_at <= cutoff))
