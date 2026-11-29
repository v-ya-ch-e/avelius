"""Idempotently seed the fictional path. Run with python -m app.seed."""
from uuid import UUID

from avelius_contracts import v2
from avelius_contracts.examples import example_v2
from avelius_contracts.keys import local_http_enabled
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .db import transaction
from .models import PathHead, PathRevision
from .path_authoring import create_character, validate_draft


def seed_path(session: Session, path_id: UUID = UUID(int=1000)) -> bool:
    """Install the teaching path once without changing saved data."""
    draft = v2.PathDraft.model_validate(example_v2("draft"))
    if not local_http_enabled():
        # Only the isolated fixture stack exercises the synthetic privacy probes.
        for case in draft.cases:
            case.reactions = [reaction for reaction in case.reactions if reaction.id != UUID(int=2010)]
        for step in draft.steps:
            for objective in step.objectives:
                objective.demonstrated = objective.demonstrated.removesuffix(" EXAM_PRIVATE_V2_4Q")
    validate_draft(draft)
    for data in example_v2("characters"):
        create_character(session, v2.Character.model_validate(data))
    created = session.scalar(insert(PathHead).values(id=path_id, revision=1)
                             .on_conflict_do_nothing().returning(PathHead.id))
    if created is None:
        return False
    session.add(PathRevision(path_id=path_id, revision=1, document=draft.model_dump(mode="json"),
                             saved_by="seed"))
    session.flush()
    return True


if __name__ == "__main__":
    with transaction() as session:
        seed_path(session)
