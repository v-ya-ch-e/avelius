"""Durable voice session intent, credential replay, liveness and independent cleanup."""
from contextlib import contextmanager
from datetime import timedelta
import os
from typing import Literal
from uuid import UUID

from avelius_contracts.access import Claims, SafeError, response, user_auth
from avelius_contracts.models import Attempt as AttemptDTO, Bundle, Join, Wire
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends
from pydantic import TypeAdapter
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import jobs, voice
from .attempts import get_attempt, lock_key, project
from .db import engine, transaction
from .models import Attempt
from .retention import retention_days

router = APIRouter()
join_codec = TypeAdapter(Join)


class JoinBody(Wire):
    client: Literal["web", "ios"]


class EndBody(Wire):
    reason: Literal["ended_by_student", "interrupted"]


def seconds(setting, default):
    return timedelta(seconds=max(1, int(os.getenv(setting, default))))


def _deadline(a):
    if a.phase == "joining":
        return a.created_at + seconds("JOIN_DEADLINE_SECONDS", 30)
    return a.last_activity_at + seconds("IDLE_TIMEOUT_SECONDS", 60) + timedelta(seconds=10)


def _finish(session, a, reason, now):
    if a.phase == "ended":
        return
    a.phase = "ended"
    a.ended_at = max(now, a.started_at or a.created_at)
    a.outcome = reason if a.started_at else "failed_to_start"
    a.join_secret_enc = None
    a.review_status = "preparing"
    if a.provider_conversation_id:
        a.closure = "closing"
        jobs.enqueue(session, a.id, "close", 0, now)
    elif a.join_intent_at:
        a.closure = "unconfirmed"
    settle_at = now if a.final_digest or not a.provider_conversation_id else now + seconds("FINALIZE_WAIT_SECONDS", 60)
    jobs.enqueue(session, a.id, "finalize", 0, settle_at)


def observe(a: Attempt, event_type: str, now):
    if a.phase == "ended" or now >= _deadline(a):
        # A late SDK observation cannot extend a deadline between sweeps.
        return
    if not a.provider_conversation_id:
        raise SafeError(409, "session_unbound", "Join the call first.")
    if event_type == "connected":
        if a.phase == "joining":
            a.phase = "active"
            a.started_at = max(a.created_at, now)
        a.join_secret_enc = None
    if a.phase == "active" and event_type in ("connected", "heartbeat"):
        a.last_activity_at = max(a.last_activity_at, now)


def expire_calls(now=None):
    now = now or jobs.utcnow()
    join_cutoff = now - seconds("JOIN_DEADLINE_SECONDS", 30)
    idle_cutoff = now - seconds("IDLE_TIMEOUT_SECONDS", 60) - timedelta(seconds=10)
    with transaction() as session:
        query = select(Attempt).where(
            ((Attempt.phase == "joining") & (Attempt.created_at <= join_cutoff)) |
            ((Attempt.phase == "active") & (Attempt.last_activity_at <= idle_cutoff))
        ).order_by(Attempt.id).limit(100).with_for_update(skip_locked=True)
        for attempt in session.scalars(query):
            _finish(session, attempt, "interrupted", now)


def _limits(session, a, now):
    # Hold until intent commits, so concurrent owners cannot take the last slot twice.
    lock_key(session, "voice-capacity", "global")
    window = seconds("JOIN_WINDOW_SECONDS", 60)
    base = select(func.count()).select_from(Attempt).where(Attempt.owner_sub == a.owner_sub)
    recent = session.scalar(base.where(Attempt.join_intent_at > now-window))
    live = select(func.count()).select_from(Attempt).where(
        Attempt.join_intent_at.is_not(None),
        (Attempt.phase != "ended") | Attempt.closure.in_(["closing", "unconfirmed"]),
    )
    owner_live = session.scalar(live.where(Attempt.owner_sub == a.owner_sub))
    total_live = session.scalar(live)
    if (recent >= int(os.getenv("MAX_JOINS_PER_MINUTE", 6))
            or owner_live >= int(os.getenv("MAX_SIMULTANEOUS_CALLS", 2))
            or total_live >= int(os.getenv("MAX_GLOBAL_CALLS", 12))):
        raise SafeError(429, "join_limit", "Try joining again later.", retry_after=int(window.total_seconds()))


@contextmanager
def _serial_joins(aid):
    # A session lock spans the durable intent commit and the provider call. End uses only a row lock.
    # Connection termination also releases the lock after process death; the intent survives.
    key = {"key": f"voice-join:{aid}"}
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(hashtextextended(:key, 0))"), key)
        conn.commit()
        try:
            with Session(conn, expire_on_commit=False) as session:
                yield session
        finally:
            conn.rollback()
            conn.execute(text("SELECT pg_advisory_unlock(hashtextextended(:key, 0))"), key)
            conn.commit()


def _cipher():
    key = os.getenv("JOIN_ENCRYPTION_KEY")
    if not key:
        raise SafeError(503, "voice_unavailable", "Call connection is unavailable.")
    return Fernet(key)


def _join(aid, client, claims, clock):
    with _serial_joins(aid) as session:
        with session.begin():
            a = get_attempt(session, aid, claims, owner_only=True, lock=True)
            now = clock()
            if a.phase == "ended":
                raise SafeError(409, "call_ended", "The call has ended.")
            if now >= _deadline(a):
                _finish(session, a, "interrupted", now)
                expired = True
            else:
                expired = False
                if a.join_client and a.join_client != client:
                    raise SafeError(409, "client_changed", "Use the original call client.")
                if a.join_secret_enc and a.join_expires_at > now:
                    return join_codec.validate_json(_cipher().decrypt(a.join_secret_enc))
                if a.phase == "joining" and a.join_intent_at:
                    raise SafeError(409, "join_unconfirmed", "End this attempt and start a new call.")
                if a.phase == "active" and a.reconnect_attempted:
                    raise SafeError(409, "resume_exhausted", "End this attempt to review the call.")
                # Verify local key before making a potentially billable provider request.
                cipher = _cipher()
                resume = a.phase == "active"
                if resume:
                    a.reconnect_attempted = True
                else:
                    _limits(session, a, now)
                    a.join_intent_at = now
                    a.join_client = client
                original = a.provider_conversation_id
                bundle = Bundle.model_validate(a.bundle)
        if expired:
            raise SafeError(409, "call_ended", "The call has ended.")
        # The intent above is durable even when the process exits here.
        try:
            adapter = voice.get_adapter()
            if resume:
                issued = adapter.resume(original, client)
                if issued is None or issued.conversation_id != original:
                    raise SafeError(409, "resume_unavailable", "End this attempt to review the call.")
            else:
                if not adapter.check_retention(retention_days()):
                    raise voice.VoiceUnavailable("Privacy configuration unavailable")
                issued = adapter.issue(aid, bundle, client)
        except voice.AmbiguousIssue:
            raise SafeError(503, "join_unconfirmed", "End this attempt and start a new call.") from None
        except voice.VoiceUnavailable:
            # Only a definite pre-issuance rejection is safe to retry.
            if not resume:
                with session.begin():
                    a = session.get(Attempt, aid, with_for_update=True, populate_existing=True)
                    if a and a.phase == "joining":
                        a.join_intent_at = a.join_client = None
            raise SafeError(503, "voice_unavailable", "Call connection is unavailable.") from None
        with session.begin():
            a = session.get(Attempt, aid, with_for_update=True, populate_existing=True)
            a.provider_conversation_id = issued.conversation_id
            now = clock()
            if a.phase != "ended" and (now >= _deadline(a) or issued.join.expires_at <= now):
                _finish(session, a, "interrupted", now)
            ended = a.phase == "ended"
            if ended:
                a.closure = "closing"
                jobs.enqueue(session, aid, "close", 0, now)
            else:
                from .disclosure import record_opening
                if not resume:
                    record_opening(session, a)
                a.closure = "open"
                a.join_expires_at = issued.join.expires_at
                a.join_secret_enc = cipher.encrypt(join_codec.dump_json(issued.join))
        if ended:
            raise SafeError(409, "call_ended", "The call has ended.")
        return issued.join


@router.post("/v1/attempts/{attempt_id}/join", response_model=Join)
def join(attempt_id: UUID, body: JoinBody, claims: Claims = Depends(user_auth)):
    try:
        return _join(attempt_id, body.client, claims, jobs.utcnow)
    except SafeError as exc:
        result = response(exc)
        if exc.status in {409, 429, 503}:
            result.headers["Location"] = f"/v1/attempts/{attempt_id}"
        return result


@router.post("/v1/attempts/{attempt_id}/end", response_model=AttemptDTO, response_model_exclude_unset=True)
def end(attempt_id: UUID, body: EndBody, claims: Claims = Depends(user_auth)):
    with transaction() as session:
        a = get_attempt(session, attempt_id, claims, owner_only=True, lock=True)
        _finish(session, a, body.reason, jobs.utcnow())
        return project(a)


def close_handler(attempt_id, revision, now):
    with transaction() as session:
        cid = session.get(Attempt, attempt_id).provider_conversation_id
    if not cid or not voice.get_adapter().close(cid):
        raise voice.VoiceUnavailable("Call closure unconfirmed")

    def apply(session):
        session.get(Attempt, attempt_id).closure = "confirmed"
    return apply
