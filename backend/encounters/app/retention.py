"""Local expiry. Issuance requires provider-managed transcript expiry and disabled raw audio."""
import os
from datetime import timedelta

from sqlalchemy import delete, update

from .db import transaction
from .jobs import utcnow
from .models import Attempt
from .models_v2 import PathAttempt, PathWorkerState


def retention_days():
    days = int(os.getenv("AVELIUS_RETENTION_DAYS", "7"))
    if not 1 <= days <= 90:
        raise ValueError("Retention must be between one and ninety days")
    return days


def maintain(now=None):
    timestamp = now or utcnow()
    with transaction() as session:
        session.execute(update(Attempt).where(
            Attempt.join_secret_enc.is_not(None), Attempt.join_expires_at <= timestamp
        ).values(join_secret_enc=None))
        session.execute(delete(Attempt).where(
            Attempt.created_at <= timestamp - timedelta(days=retention_days())))
        session.execute(update(PathAttempt).where(
            PathAttempt.ticket_nonce.is_not(None), PathAttempt.ticket_expires_at <= timestamp
        ).values(ticket_nonce=None, ticket_expires_at=None))
        session.execute(delete(PathAttempt).where(
            PathAttempt.created_at <= timestamp - timedelta(days=retention_days())))
        session.execute(delete(PathWorkerState).where(
            PathWorkerState.key.like("voice-issuance:%"),
            PathWorkerState.updated_at <= timestamp - timedelta(days=retention_days())))
