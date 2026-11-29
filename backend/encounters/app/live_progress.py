"""Learner-safe provisional marks on an active published practice attempt."""
import json
from hashlib import sha256
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from avelius_contracts.v2 import Wire
from .assessment import assessable_turns
from .attempts_v2 import get_attempt, not_found
from .db import transaction
from .models_v2 import PathObservation, TranscriptSnapshot
from .product_access import ProductAccess, user_auth

router = APIRouter()
STRENGTH = {"partly_demonstrated": 1, "demonstrated": 2}


class ObjectiveProgress(Wire):
    id: UUID
    label: str
    status: Literal["pending", "partly_demonstrated", "demonstrated"]


class LiveProgress(Wire):
    revision: int
    objectives: list[ObjectiveProgress]


def enabled(attempt):
    return attempt.mode == "practice" and attempt.phase == "active" and attempt.live_progress


def snapshot_turns(session, attempt, revision=None):
    revision = attempt.transcript_revision if revision is None else revision
    snapshot = session.get(TranscriptSnapshot, (attempt.id, revision)) if revision else None
    return assessable_turns(snapshot.turns) if snapshot is not None else []


def _fingerprint(turns):
    return sha256(json.dumps(turns, sort_keys=True).encode()).hexdigest()


def _marks(session, attempt, turns=None):
    observation = session.scalar(select(PathObservation).where(PathObservation.attempt_id == attempt.id,
        PathObservation.revision <= attempt.transcript_revision).order_by(PathObservation.revision.desc()).limit(1))
    if observation is None:
        return {}
    marks = observation.content.get("marks", {})
    if not marks or observation.revision == attempt.transcript_revision:
        return marks

    if turns is None:
        turns = snapshot_turns(session, attempt)
    fingerprints = {size: _fingerprint(turns[:size]) for size in {mark["prefix_size"] for mark in marks.values()}}
    # Validate the context as well as the cited words. A newly transcribed earlier
    # disclosure can change whether a subsequent action established the objective.
    return {objective_id: mark for objective_id, mark in marks.items()
            if mark["fingerprint"] == fingerprints[mark["prefix_size"]]}


def all_demonstrated(session, attempt):
    if not enabled(attempt):
        return False
    objectives = attempt.pin["assessment"]["objectives"]
    return bool(objectives) and not remaining_objectives(session, attempt)


def remaining_objectives(session, attempt, turns=None):
    marks = _marks(session, attempt, turns)
    return [obj for obj in attempt.pin["assessment"]["objectives"]
            if marks.get(obj["id"], {}).get("status") != "demonstrated"]


def save_observation(session, attempt, source, current, results):
    """Merge supported positive evidence under the attempt lock."""
    marks = _marks(session, attempt, current)
    positions = {turn["id"]: index for index, turn in enumerate(source)}
    for result in results:
        objective_id, status = result["objective_id"], result["status"]
        through = max(positions[item["turn_id"]] for item in result["evidence"]) + 1
        if source[:through] != current[:through]:
            continue
        prior = marks.get(objective_id)
        if prior and (STRENGTH[prior["status"]], -prior["prefix_size"]) >= (STRENGTH[status], -through):
            continue
        marks[objective_id] = {"status": status, "prefix_size": through, "fingerprint": _fingerprint(source[:through]),
                               "turn_ids": [item["turn_id"] for item in result["evidence"]]}
    statement = insert(PathObservation).values(attempt_id=attempt.id, revision=attempt.transcript_revision,
                                                 content={"marks": marks})
    session.execute(statement.on_conflict_do_update(index_elements=["attempt_id", "revision"],
                                                     set_={"content": statement.excluded.content}))
    session.execute(delete(PathObservation).where(PathObservation.attempt_id == attempt.id,
                                                  PathObservation.revision != attempt.transcript_revision))


@router.get("/v2/attempts/{attempt_id}/live-progress")
def live_progress(attempt_id: UUID, access: ProductAccess = Depends(user_auth)) -> LiveProgress:
    with transaction() as session:
        attempt, _ = get_attempt(session, attempt_id, access, owner_only=True, lock=True)
        if not enabled(attempt):
            raise not_found()
        marks = _marks(session, attempt)
        return LiveProgress(revision=attempt.transcript_revision, objectives=[
            ObjectiveProgress(id=obj["id"], label=obj["public_focus"],
                              status=marks.get(obj["id"], {}).get("status", "pending"))
            for obj in attempt.pin["assessment"]["objectives"]])
