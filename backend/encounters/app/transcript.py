"""Publish transcript and review eligibility under the same parent-row lock."""
from dataclasses import fields, replace
from uuid import uuid4

from avelius_contracts.access import SafeError
from pydantic import ValidationError
from sqlalchemy import select

from . import jobs, voice
from .models import DisclosureEvent, Turn
from .reconciliation import TurnState, assessable_turns, completeness, public_turns, reconcile, verify_playback
from .webhook import Conversation, normalize


def turns_for(session, attempt):
    return list(session.scalars(select(Turn).where(Turn.attempt_id == attempt.id)))


def save_rows(session, attempt, old, new):
    existing = {r.id: r for r in old}
    for state in new:
        row = existing.get(state.id)
        if row is None:
            row = Turn(id=state.id, attempt_id=attempt.id)
            session.add(row)
        for f in fields(TurnState):
            setattr(row, f.name, getattr(state, f.name))
    session.flush()


def project(rows):
    return public_turns(rows), assessable_turns(rows)


def _reveals(session, attempt, rows):
    turns = {r.id: r for r in rows}
    events = list(session.scalars(select(DisclosureEvent).where(DisclosureEvent.attempt_id == attempt.id)))
    existing = {(e.fact_id, e.trigger_turn_id, e.patient_turn_id): e for e in events if e.state == "revealed"}
    for event in events:
        if event.state != "permitted":
            continue
        row = turns.get(event.patient_turn_id)
        if not row or row.delivery not in {"partial", "played"}:
            continue
        phrase = row.source_state.get("fact_wordings", {}).get(str(event.fact_id))
        if phrase and phrase in row.text[:row.verified_prefix_chars]:
            key = (event.fact_id, event.trigger_turn_id, event.patient_turn_id)
            if existing.pop(key, None) is None:
                session.add(DisclosureEvent(id=uuid4(), attempt_id=attempt.id, state="revealed",
                                            fact_id=event.fact_id, trigger_turn_id=event.trigger_turn_id,
                                            patient_turn_id=row.id, at_ms=row.start_ms))
    for obsolete in existing.values():
        session.delete(obsolete)


def publish(session, attempt, before, rows, now, *, settle=False):
    status = attempt.transcript_status
    if attempt.phase == "ended" and (settle or status != "pending" or attempt.final_digest):
        status = completeness(rows, has_gaps=attempt.transcript_has_gaps, final_received=bool(attempt.final_digest))
    _reveals(session, attempt, rows)
    after = project(rows)
    if before == after and status == attempt.transcript_status:
        return
    attempt.transcript_revision += 1
    attempt.transcript_status = status
    if attempt.phase != "ended":
        return
    attempt.review_status = "preparing"
    attempt.review_reason = None
    if status == "pending":
        return
    if after[1]:
        jobs.enqueue(session, attempt.id, "review", attempt.transcript_revision, now)
    else:
        attempt.review_status = "unavailable"
        attempt.review_reason = "no_usable_transcript"


def settle_local(session, attempt, now):
    rows = turns_for(session, attempt)
    publish(session, attempt, project(rows), rows, now, settle=True)


def within_recording(attempt, offset_ms):
    if not attempt.ended_at:
        return True
    if not attempt.started_at:
        return False
    return offset_ms <= (attempt.ended_at - attempt.started_at).total_seconds() * 1000


def apply_pending(attempt, states, adapter):
    pending = dict(attempt.pending_playback)
    for i, row in enumerate(states):
        if row.speaker != "patient":
            continue
        for key in row.source_keys.values():
            event = pending.pop(key, None)
            if event and within_recording(attempt, row.start_ms + event["offset"]):
                prefix = adapter.playback_prefix(attempt.provider_conversation_id, key, event["offset"])
                states[i] = verify_playback(row, event["offset"], event["interrupted"], prefix)
                row = states[i]
    attempt.pending_playback = pending


def apply_final(session, attempt, final, now, *, authoritative=False):
    if attempt.final_digest == final.digest:
        if final.revision is not None:
            attempt.final_source_revision = max(final.revision, attempt.final_source_revision or 0)
        return
    if final.revision is not None and attempt.final_source_revision is not None:
        if final.revision < attempt.final_source_revision:
            return
    unordered = attempt.final_digest and (final.revision is None or final.revision == attempt.final_source_revision)
    if unordered and not authoritative:
        current = voice.get_adapter().fetch_transcript(final.conversation_id)
        if current is None:
            raise SafeError(503, "transcript_unavailable", "The transcript is temporarily unavailable.")
        try:
            data = Conversation.model_validate(current)
        except ValidationError:
            raise SafeError(503, "transcript_unavailable", "The transcript is temporarily unavailable.") from None
        if data.conversation_id != attempt.provider_conversation_id:
            raise SafeError(503, "transcript_unavailable", "The transcript is temporarily unavailable.")
        return apply_final(session, attempt, normalize(data), now, authoritative=True)
    rows = turns_for(session, attempt)
    before = project(rows)
    revision = final.revision if final.revision is not None else (attempt.final_source_revision or 0) + 1
    if authoritative:
        revision = max(revision, (attempt.final_source_revision or 0) + 1)
    entries = [replace(e, revision=revision) for e in final.entries]
    selected = [e for e in entries if attempt.started_at and within_recording(attempt, e.start_ms)]
    result = reconcile(rows, selected, snapshot=True)
    attempt.final_digest = final.digest
    attempt.final_source_revision = revision
    attempt.transcript_has_gaps = result.ambiguous or len(selected) != len(entries)
    apply_pending(attempt, result.turns, voice.get_adapter())
    save_rows(session, attempt, rows, result.turns)
    publish(session, attempt, before, result.turns, now)
