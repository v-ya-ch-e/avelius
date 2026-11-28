"""Permission decisions precede synthesis. T2 alone reconciles disclosure of delivered words."""
from datetime import UTC, datetime
import hashlib
import json
from typing import Annotated, Literal
from uuid import uuid4

from avelius_contracts.access import SafeError, adapter_auth
from avelius_contracts.models import Bundle, Offset, Wire
from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from .db import transaction
from .models import Attempt, DisclosureEvent, Turn
from .voice_policy import authored_actor, render, select_reply

router = APIRouter(dependencies=[Depends(adapter_auth)])
Key = Annotated[str, Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_.:-]+$")]


class TurnRequest(Wire):
    conversation_id: Key
    source_turn_key: Key
    source_revision: Offset
    student_text: Annotated[str, Field(min_length=1, max_length=4000)]


class Reply(Wire):
    reply_text: str


def _turn(session, attempt, speaker, source, key, at_ms):
    rows = session.scalars(select(Turn).where(Turn.attempt_id == attempt.id, Turn.speaker == speaker))
    row = next((r for r in rows if key in r.source_keys.values()), None)
    if row is None:
        row = Turn(id=uuid4(), attempt_id=attempt.id, speaker=speaker, start_ms=at_ms, text="",
                   delivery="unverified", finality="provisional", verified_prefix_chars=0,
                   source_state={}, source_keys={})
        session.add(row)
    row.source_keys = {**row.source_keys, source: key}
    return row


def _permit(session, attempt, patient, student, wordings):
    for fact_id in wordings:
        session.add(DisclosureEvent(attempt_id=attempt.id, fact_id=fact_id, state="permitted",
                                    trigger_turn_id=student.id if student else None,
                                    patient_turn_id=patient.id, at_ms=patient.start_ms))


def record_opening(session, attempt):
    """Called once under the attempt lock when E4 commits the remote binding."""
    bundle = Bundle.model_validate(attempt.bundle)
    preset = bundle.selected_preset
    patient = _turn(session, attempt, "patient", "approved", "opening", 0)
    if patient.source_state.get("opening"):
        return
    patient.text = preset.opening
    openable = {r.fact_id for r in bundle.rules if r.mode == "opening"}
    wordings = {fact.id: fact.patient_wording for fact in bundle.facts
                if fact.id in preset.opening_fact_ids and fact.id in openable}
    patient.source_state = {**patient.source_state, "opening": True,
                            "fact_wordings": {str(k): v for k, v in wordings.items()}}
    session.flush()
    _permit(session, attempt, patient, None, wordings)


def _spoken_history(session, attempt, excluded_ids):
    # Only independently corroborated, actually heard patient words can prime a follow-up.
    rows = session.scalars(select(Turn).where(
        Turn.attempt_id == attempt.id, Turn.speaker == "patient", Turn.verified_prefix_chars > 0,
        Turn.delivery.in_(["partial", "played"]), Turn.id.not_in(excluded_ids)
    ).order_by(Turn.start_ms.desc(), Turn.id.desc()).limit(4))
    return tuple(reversed([r.text[:r.verified_prefix_chars] for r in rows]))


def approve(request: TurnRequest, actor=authored_actor) -> str:
    digest = hashlib.sha256(request.student_text.encode()).hexdigest()
    with transaction() as session:
        attempt = session.scalar(select(Attempt).where(
            Attempt.provider_conversation_id == request.conversation_id).with_for_update())
        if attempt is None:
            raise SafeError(404, "not_found", "Voice session not found.")
        if attempt.phase != "active":
            raise SafeError(409, "call_not_active", "The call is not active.")
        at_ms = max(0, int((datetime.now(UTC) - attempt.started_at).total_seconds() * 1000))
        student = _turn(session, attempt, "student", "adapter", request.source_turn_key, at_ms)
        patient = _turn(session, attempt, "patient", "approved", request.source_turn_key + ":reply", at_ms + 1)
        prior = patient.source_state.get("approval")
        if prior and request.source_revision <= prior["revision"]:
            if request.source_revision == prior["revision"] and prior["digest"] == digest:
                return prior["reply_text"]
            raise SafeError(409, "turn_superseded", "Use the current turn revision.")
        bundle = Bundle.model_validate(attempt.bundle)
        spoken = _spoken_history(session, attempt, [student.id, patient.id])
        allowed = select_reply(bundle, request.student_text, spoken)
        reply = render(bundle, allowed, spoken, actor)
        if "client" not in student.source_keys and student.finality != "final":
            student.text = request.student_text
            student.source_revision = request.source_revision
        if patient.finality != "final" and not patient.verified_prefix_chars:
            patient.text = reply
            patient.source_revision = request.source_revision
        patient.source_state = {
            **patient.source_state,
            "approval": {"revision": request.source_revision, "digest": digest, "reply_text": reply},
            "fact_wordings": {str(k): v for k, v in allowed.fact_wordings.items()},
        }
        session.flush()
        if prior:
            # Keep permissions for an actually delivered fact; retract a superseded pending one.
            events = list(session.scalars(select(DisclosureEvent).where(
                DisclosureEvent.attempt_id == attempt.id, DisclosureEvent.patient_turn_id == patient.id)))
            confirmed = {event.fact_id for event in events if event.state == "revealed"}
            for event in events:
                if event.state == "permitted" and event.fact_id not in allowed.fact_wordings and event.fact_id not in confirmed:
                    session.delete(event)
            existing = {e.fact_id for e in events if e.state == "permitted"}
        else:
            existing = set()
        _permit(session, attempt, patient, student, allowed.fact_wordings.keys() - existing)
        return reply


@router.post("/internal/v1/voice/turn", response_model=Reply)
def handle_turn(request: TurnRequest):
    return Reply(reply_text=approve(request))


class Message(BaseModel):
    role: str
    content: Annotated[str, Field(max_length=8000)]


class ChatCompletion(BaseModel):
    # Only the last user utterance is consumed. Provider tools, extra_body, system messages
    # and claimed user identity are never used to derive conversation or disclosure permission.
    model: Annotated[str, Field(max_length=160)]
    messages: Annotated[list[Message], Field(min_length=1, max_length=200)]
    stream: Literal[True]


@router.post("/internal/v1/voice/chat/completions")
def custom_llm(request: ChatCompletion,
               conversation_id: Annotated[Key, Header(alias="X-Conversation-ID")],
               source_key: Annotated[Key, Header(alias="X-Source-Turn-Key")],
               revision: Annotated[int, Header(alias="X-Source-Revision", ge=0)]):
    message = request.messages[-1]
    if message.role != "user" or not message.content.strip() or len(message.content) > 4000:
        raise SafeError(422, "invalid_turn", "An actual learner utterance is required.")
    text = approve(TurnRequest(conversation_id=conversation_id, source_turn_key=source_key,
                               source_revision=revision, student_text=message.content))
    chunk = {"id": f"chatcmpl-{uuid4()}", "object": "chat.completion.chunk",
             "created": int(datetime.now(UTC).timestamp()), "model": request.model}
    def stream():
        for delta, reason in [({"role": "assistant", "content": text}, None), ({}, "stop")]:
            yield "data: " + json.dumps({**chunk, "choices": [{"index": 0, "delta": delta,
                                                                 "finish_reason": reason}]}) + "\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")
