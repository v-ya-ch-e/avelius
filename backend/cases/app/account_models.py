"""Storage for account authentication. The wire models live in the shared contract."""
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


class AccountRow(Base):
    __tablename__ = "accounts"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    subject: Mapped[str]
    role: Mapped[str]
    display_name: Mapped[str]
    email: Mapped[str]
    normalized_email: Mapped[str]
    password_hash: Mapped[str]


class SessionRow(Base):
    __tablename__ = "account_sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    kind: Mapped[str]
    current_digest: Mapped[bytes]
    idle_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RefreshCredential(Base):
    __tablename__ = "account_refresh_credentials"

    digest: Mapped[bytes] = mapped_column(primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("account_sessions.id"))
    operation_id: Mapped[UUID | None]
    replay_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    successor_digest: Mapped[bytes | None]
    successor_ciphertext: Mapped[bytes | None]


class RateCounter(Base):
    __tablename__ = "account_rate_counters"

    operation: Mapped[str] = mapped_column(primary_key=True)
    bucket: Mapped[bytes] = mapped_column(primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    requests: Mapped[int]
