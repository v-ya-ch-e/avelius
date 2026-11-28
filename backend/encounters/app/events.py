from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from avelius_contracts.access import Claims, SafeError, educator, user_auth
from avelius_contracts.models import ClientEvent, DisclosureEvent as DisclosureDTO, Turn as TurnDTO, Wire
from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import Field, ValidationError
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from . import jobs, lifecycle, transcript, voice, webhook
from .attempts import get_attempt
from .db import transaction
from .models import Attempt, DisclosureEvent, EventReceipt
from .reconciliation import Observation, TurnState, public_turns, reconcile, verify_playback

router = APIRouter()


class EventBatch(Wire):
    events: Annotated[list[ClientEvent], Field(max_length=256)]


class TranscriptRead(Wire):
    revision: int
    turns: list[TurnDTO]


class DisclosureRead(Wire):
    draft_revision: int
    events: list[DisclosureDTO]


def receipt(session, aid, source, key):
    if session.get(EventReceipt, (aid, source, key)):
        return False
    session.add(EventReceipt(attempt_id=aid, source=source, event_key=key))
    session.flush()
    return True


def _playback(attempt, states, event):
    data = event.data
    key = data.source_turn_key
    if not transcript.within_recording(attempt, data.played_through_ms):
        raise SafeError(422, "outside_call", "The playback is outside the recorded interval.")
    for i, row in enumerate(states):
        if row.speaker == "patient" and key in row.source_keys.values():
            if not transcript.within_recording(attempt, row.start_ms + data.played_through_ms):
                raise SafeError(422, "outside_call", "The playback is outside the recorded interval.")
            prefix = voice.get_adapter().playback_prefix(attempt.provider_conversation_id, key, data.played_through_ms)
            states[i] = verify_playback(row, data.played_through_ms, data.interrupted, prefix)
            return
    pending = dict(attempt.pending_playback)
    old = pending.get(key)
    if old and ((old["interrupted"] and data.played_through_ms > old["offset"]) or
                (data.played_through_ms < old["offset"] and not data.interrupted)):
        return
    if not old and len(pending) >= 4096:
        raise SafeError(422, "invalid_fields", "Too many unmatched playback events.")
    pending[key] = {"offset": data.played_through_ms, "interrupted": data.interrupted or bool(old and old["interrupted"])}
    attempt.pending_playback = pending


@router.post("/v1/attempts/{a}/events", status_code=204)
def client_events(a: UUID, body: EventBatch, claims: Claims = Depends(user_auth),
                  conversation: Annotated[str | None, Header(alias="X-Conversation-ID")] = None):
    with transaction() as session:
        attempt = get_attempt(session, a, claims, owner_only=True, lock=True)
        if not attempt.provider_conversation_id or (conversation and conversation != attempt.provider_conversation_id):
            raise SafeError(409, "session_unbound", "The session does not match this attempt.")
        rows = transcript.turns_for(session, attempt)
        before = transcript.project(rows)
        states = [TurnState.read(row) for row in rows]
        now = jobs.utcnow()
        for event in body.events:
            if not receipt(session, a, "client", str(event.event_id)):
                continue
            if event.type in {"connected", "heartbeat"}:
                lifecycle.observe(attempt, event.type, now)
                continue
            if not attempt.started_at:
                raise SafeError(409, "call_not_connected", "Connect the call before sending transcript events.")
            if (not transcript.within_recording(attempt, event.at_ms) or
                    (event.type == "turn_update" and not transcript.within_recording(attempt, event.data.start_ms))):
                raise SafeError(422, "outside_call", "The event is outside the recorded interval.")
            if event.type == "playback":
                _playback(attempt, states, event)
            else:
                data = event.data
                obs = Observation(data.speaker, data.start_ms, data.text, data.source_turn_key, data.update_no,
                                  "client", interrupted=data.interrupted)
                result = reconcile(states, [obs])
                if result.ambiguous:
                    raise SafeError(422, "invalid_turn", "The turn identity is inconsistent.")
                states = result.turns
                transcript.apply_pending(attempt, states, voice.get_adapter())
        transcript.save_rows(session, attempt, rows, states)
        transcript.publish(session, attempt, before, states, now)
    return Response(status_code=204)


@router.get("/v1/attempts/{a}/transcript", response_model=TranscriptRead)
def read_transcript(a: UUID, revision: Annotated[int | None, Query(ge=0)] = None,
                    claims: Claims = Depends(user_auth)):
    with transaction() as session:
        attempt = get_attempt(session, a, claims, lock=True)
        if revision is not None and revision != attempt.transcript_revision:
            raise SafeError(409, "revision_changed", "Refresh the attempt to read its current transcript.",
                            current_revision=attempt.transcript_revision)
        return TranscriptRead(revision=attempt.transcript_revision,
                              turns=public_turns(transcript.turns_for(session, attempt)))


@router.get("/v1/studio/previews/{a}/disclosures", response_model=DisclosureRead)
def preview_disclosures(a: UUID, claims: Claims = Depends(educator)):
    with transaction() as session:
        attempt = get_attempt(session, a, claims, lock=True)
        if not attempt.is_preview:
            raise SafeError(404, "not_found", "Resource not found.")
        rows = session.scalars(select(DisclosureEvent).where(DisclosureEvent.attempt_id == a)
                               .order_by(DisclosureEvent.at_ms, DisclosureEvent.id))
        return DisclosureRead(draft_revision=attempt.draft_revision,
                              events=[DisclosureDTO.model_validate(e, from_attributes=True) for e in rows])


def ingest_final(final):
    with transaction() as session:
        attempt = session.scalar(select(Attempt).where(Attempt.provider_conversation_id == final.conversation_id)
                                 .with_for_update())
        if attempt and receipt(session, attempt.id, "elevenlabs", final.receipt):
            transcript.apply_final(session, attempt, final, jobs.utcnow())


@router.post("/webhooks/elevenlabs")
async def elevenlabs(request: Request, signature: Annotated[str | None, Header(alias="ElevenLabs-Signature")] = None):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 2_000_000:
            raise SafeError(422, "invalid_callback", "Invalid transcript callback.")
        raw.extend(chunk)
    body = bytes(raw)
    webhook.authenticate(body, signature, int(datetime.now(UTC).timestamp()))
    final = webhook.parse(body)
    await run_in_threadpool(ingest_final, final)
    return {"accepted": True}


def finalize_handler(attempt_id: UUID, revision: int, now: datetime):
    with transaction() as session:
        attempt = session.get(Attempt, attempt_id)
        cid, digest = attempt.provider_conversation_id, attempt.final_digest
    final = None
    if cid and not digest:
        try:
            current = voice.get_adapter().fetch_transcript(cid)
            if current:
                data = webhook.Conversation.model_validate(current)
                if data.conversation_id == cid:
                    final = webhook.normalize(data)
        except (voice.VoiceUnavailable, ValidationError):
            # On the deadline use local evidence. A signed late callback can improve it.
            pass

    def apply(session):
        attempt = session.get(Attempt, attempt_id, with_for_update=True)
        if final and attempt.final_digest == digest:
            transcript.apply_final(session, attempt, final, now, authoritative=True)
        transcript.settle_local(session, attempt, now)

    return apply
