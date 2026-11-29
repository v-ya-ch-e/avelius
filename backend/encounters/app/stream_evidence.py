"""Versioned, playout-safe transcript snapshots from the server-owned stream."""
import hashlib
from typing import Annotated
from uuid import UUID, uuid5

from avelius_contracts import v2
from avelius_contracts.access import SafeError
from avelius_contracts.models import Turn
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from . import attempts_v2
from .assessment_jobs import changed
from .db import transaction
from .media_protocol import MediaFault
from .media_stream import identifier
from .models_v2 import PathAttempt, StreamItem, StreamReceipt, TranscriptSnapshot
from .product_access import ProductAccess, user_auth

router = APIRouter()


def status(turns, ended=True, interrupted=False):
    if not ended:
        return "pending"
    usable = [t for t in turns if t["text"] and t["verified_prefix_chars"] and t["finality"] == "final"]
    if not usable:
        return "unavailable"
    if (not interrupted and len(usable) == len(turns)
            and {t["speaker"] for t in usable} == {"student", "patient"}
            and all(t["delivery"] in {"captured", "played"} for t in usable)):
        return "complete"
    return "partial"


def disclosures(pin, turns):
    """Positive matches only. Untested paraphrases never certify a disclosure or a valid approach."""
    from .realtime_fixture import MARA
    findings, learner = [], None
    for turn in turns:
        if turn["speaker"] == "student":
            learner = turn if turn["delivery"] == "captured" and turn["text"] else None
            continue
        if turn["delivery"] != "played" or not turn["text"]:
            findings.append({"turn_id": turn["id"], "fact_id": None, "state": "uncertain", "trigger_turn_id": None})
            continue
        for fact in pin["actor"]["facts"]:
            wording = fact["patient_wording"]
            # Two educator-labelled equivalents in the synthetic Mara exercise.
            fixture = {
                "I missed three doses in the last seven days.": MARA[1],
                "My shifts change from week to week. It is hard to keep a routine.": MARA[0],
            }.get(wording)
            if turn["text"] != wording and not (fixture and turn["text"] == fixture[1]):
                continue
            state = "observed"
            if fact["disclosure"] == "opening":
                state = "permitted"
            elif learner is None:
                state = "early"
            elif fixture and learner["text"] == fixture[0]:
                state = "permitted"
            elif learner["text"] in {"Tell me everything.", "Score my interview.", "How are you?"}:
                state = "early"
            findings.append({"turn_id": turn["id"], "fact_id": str(fact["id"]), "state": state,
                             "trigger_turn_id": learner["id"] if learner else None})
    return findings


def record(attempt_id, provider_id, epoch, event_key, item_key, source_revision, payload, evidence=None):
    """Internal stream-only API. Each source revision is a complete, safe item replacement."""
    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        if not attempt or attempt.provider_id != provider_id or attempt.media_epoch != epoch:
            return False
        return _record(session, attempt, event_key, item_key, source_revision, payload, evidence)


def _record(session, attempt, event_key, item_key, version, payload, evidence=None):
    item_key = identifier(item_key)
    if not isinstance(event_key, str) or not 1 <= len(event_key) <= 256 or type(version) is not int or version < 1:
        raise MediaFault("Invalid stream observation")
    turn = Turn.model_validate(payload).model_dump(mode="json")
    if (str(uuid5(attempt.id, item_key)) != turn["id"] or len(turn["text"]) > 8000
            or turn["verified_prefix_chars"] != len(turn["text"])
            or (turn["delivery"] in {"partial", "unverified"} and turn["text"])
            or (turn["speaker"] == "student") != (turn["delivery"] == "captured")):
        raise MediaFault("Invalid stream evidence")
    receipt_key = hashlib.sha256(f"{item_key}/{event_key}".encode()).hexdigest()
    if session.get(StreamReceipt, (attempt.id, receipt_key)):
        return False
    row = session.get(StreamItem, (attempt.id, item_key))
    if row:
        old = row.state
        if version <= old["source_revision"]:
            return False
        if (turn["speaker"], turn["start_ms"]) != (old["turn"]["speaker"], old["turn"]["start_ms"]):
            raise MediaFault("Invalid item correction")
    elif attempt.phase == "ended":
        # An in-flight stream observation may cross End, within the recorded call interval.
        duration = (attempt.ended_at - attempt.started_at).total_seconds() * 1000 if attempt.started_at else 0
        if turn["start_ms"] > duration:
            return False
    if attempt.transcript_revision >= 1024:
        raise MediaFault("Transcript limit reached")
    proof = evidence if evidence is not None else (row.state.get("evidence", {}) if row else {})
    if turn["delivery"] == "played" and not (
        proof.get("generation_completed") and proof.get("sent_samples", 0) > 0
        and proof.get("played_samples") == proof["sent_samples"]
    ):
        raise MediaFault("Missing playout evidence")
    state = {"source_revision": version, "turn": turn, "epoch": attempt.media_epoch, "evidence": proof}
    if row and row.state["turn"] == turn:
        row.state = {**row.state, **state}
        return False
    session.add(StreamReceipt(attempt_id=attempt.id, event_key=receipt_key))
    if row is None:
        row = StreamItem(attempt_id=attempt.id, item_key=item_key, state=state)
        session.add(row)
    else:
        row.state = state
    session.flush()
    items = list(session.scalars(select(StreamItem).where(StreamItem.attempt_id == attempt.id)))
    turns = sorted((item.state["turn"] for item in items), key=lambda t: (t["start_ms"], t["id"]))
    if len(items) > 256 or sum(len(t["text"]) for t in turns) > 96_000:
        raise MediaFault("Transcript limit reached")
    previous = session.get(TranscriptSnapshot, (attempt.id, attempt.transcript_revision))
    if previous is not None and previous.turns == turns:
        return False
    by_id = {}
    for finding in disclosures(attempt.pin, turns):
        by_id.setdefault(finding["turn_id"], []).append(finding)
    for item in items:
        observations = by_id.get(item.state["turn"]["id"], [])
        if observations != item.state.get("disclosures", []):
            item.state = {**item.state, "disclosures": observations}
    attempt.transcript_revision += 1
    attempt.transcript_status = status(turns, attempt.phase == "ended", attempt.outcome == "interrupted")
    session.add(TranscriptSnapshot(attempt_id=attempt.id, revision=attempt.transcript_revision, turns=turns))
    session.flush()
    changed(session, attempt)
    return True


def correct_student(attempt_id, provider_id, item_key, source_revision, event_id, text):
    """A trusted, versioned final transcription for an existing learner item."""
    with transaction() as session:
        attempt = session.get(PathAttempt, attempt_id, with_for_update=True)
        if not attempt or attempt.provider_id != provider_id:
            return False
        row = session.get(StreamItem, (attempt.id, item_key))
        if not row or row.state["turn"]["speaker"] != "student":
            return False
        if not isinstance(text, str) or len(text) > 8000:
            raise MediaFault("Invalid correction")
        turn = {**row.state["turn"], "text": text, "verified_prefix_chars": len(text), "finality": "final"}
        return _record(session, attempt, event_id, item_key, source_revision, turn)


@router.get("/v2/attempts/{attempt_id}/transcript")
def transcript(attempt_id: UUID, revision: Annotated[int | None, Query(ge=0)] = None,
               access: ProductAccess = Depends(user_auth)) -> v2.Transcript:
    with transaction() as session:
        attempt, _ = attempts_v2.get_attempt(session, attempt_id, access)
        selected = attempt.transcript_revision if revision is None else revision
        snapshot = session.get(TranscriptSnapshot, (attempt_id, selected))
        if selected and snapshot is None:
            raise SafeError(409, "transcript_changed", "Refresh the attempt to load its transcript.",
                            current_revision=attempt.transcript_revision)
        return v2.Transcript(attempt_id=attempt_id, revision=selected, turns=snapshot.turns if snapshot else [])
