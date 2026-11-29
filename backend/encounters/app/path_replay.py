"""Create a separate practice child before the selected learner action."""
import os
from uuid import UUID

from avelius_contracts import v2
from avelius_contracts.access import SafeError
from avelius_contracts.models import Turn
from fastapi import APIRouter, Depends

from .attempts_v2 import StartKey, current_review, get_attempt, keyed_attempt, not_found, project, require_admissions
from .db import transaction
from .models_v2 import PathAttempt, TranscriptSnapshot
from .product_access import ProductAccess, learner
from .stream_evidence import review_disclosures

router = APIRouter()


def refresh():
    return SafeError(409, "checkpoint_changed", "Refresh the call summary and select an available moment.")


def checkpoint(session, parent, request):
    if parent.mode != "practice":
        raise SafeError(403, "replay_unavailable", "Only an original practice attempt has replay moments.")
    if parent.phase != "ended" or parent.transcript_revision != request.expected_revision:
        raise refresh()
    review = current_review(session, parent)
    moment = next((m for m in review.moments if m.id == request.moment_id), None) if review else None
    snapshot = session.get(TranscriptSnapshot, (parent.id, request.expected_revision))
    if moment is None or not moment.turn_ids or snapshot is None:
        raise refresh()
    # The reviewer records the triggering learner action last, preceded by its context.
    boundary = moment.turn_ids[-1]
    history = []
    for index, raw in enumerate(snapshot.turns):
        turn = Turn.model_validate(raw)
        if turn.id == boundary:
            if turn.speaker != "student" or turn.start_ms != moment.at_ms or turn.finality != "final":
                raise refresh()
            facts_by_turn = {}
            for finding in review_disclosures(session, parent, snapshot.turns[:index]):
                if finding["fact_id"] is not None and finding["state"] != "uncertain":
                    facts_by_turn.setdefault(finding["turn_id"], []).append(finding["fact_id"])
            for prior in history:
                prior["observed_fact_ids"] = facts_by_turn.get(prior["turn_id"], [])
            return boundary, history
        if turn.finality != "final" or turn.delivery not in {"captured", "played", "partial"}:
            continue
        prefix = turn.text[:turn.verified_prefix_chars]
        if prefix:
            # Only words from this preceding exchange are replayed to the actor.
            history.append({"turn_id": str(turn.id), "speaker": turn.speaker, "text": prefix})
    raise refresh()


@router.post("/v2/attempts/{attempt_id}/replays", status_code=201)
def replay(attempt_id: UUID, body: v2.Replay, start_key: StartKey, access: ProductAccess = Depends(learner)) -> v2.Attempt:
    with transaction() as session:
        _, claims = get_attempt(session, attempt_id, access, owner_only=True)
        prior = keyed_attempt(session, claims.sub, start_key)
        parent = session.get(PathAttempt, attempt_id, with_for_update=True, populate_existing=True)
        if parent is None:
            raise not_found()
        if prior:
            if (prior.mode, prior.parent_attempt_id, prior.moment_id, prior.parent_revision) != (
                "replay", parent.id, body.moment_id, body.expected_revision
            ):
                raise SafeError(409, "key_reused", "Use a new key for a new replay.")
            return project(prior)
        require_admissions(parent.pin["provider_config_version"])
        if os.getenv("AVELIUS_V2_REPLAY") != "1":
            raise SafeError(503, "replay_paused", "New replays are temporarily unavailable.")
        boundary, history = checkpoint(session, parent, body)
        child = PathAttempt(owner_sub=claims.sub, start_key=start_key, path_id=parent.path_id,
                            step_id=parent.step_id, publication_id=parent.publication_id,
                            draft_revision=parent.draft_revision, pin=parent.pin, mode="replay",
                            parent_attempt_id=parent.id, parent_revision=body.expected_revision,
                            moment_id=body.moment_id, checkpoint_turn_id=boundary, replay_history=history)
        session.add(child)
        session.flush()
        return project(child)
