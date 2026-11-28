"""Idempotently seed the fictional Mara case. Run with python -m app.seed."""
import os
from pathlib import Path
from uuid import UUID

from avelius_contracts import v2
from avelius_contracts.examples import example_v2
from avelius_contracts.models import Draft
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .case_validation import structural_checks
from .db import transaction
from .models import Case, DraftRevision, PathHead, PathRevision
from .path_authoring import create_character, validate_draft

CASE_ID = UUID(int=1)


def mara_draft() -> Draft:
    return Draft.model_validate_json(Path(__file__).with_name("case_mara_v1.json").read_bytes())


def seed(session: Session, case_id: UUID = CASE_ID) -> bool:
    document = mara_draft()
    if structural_checks(document):
        raise ValueError("Seed document has invalid authored references")
    inserted = session.scalar(insert(Case).values(id=case_id, draft_revision=1)
                              .on_conflict_do_nothing(index_elements=[Case.id]).returning(Case.id))
    if inserted is None:
        return False
    session.add(DraftRevision(case_id=case_id, revision=1, draft=document.model_dump(mode="json"),
                              saved_by="seed"))
    session.flush()
    return True


def seed_path(session: Session, path_id: UUID = UUID(int=1000)) -> bool:
    """Install the independent teaching path once, leaving authored v1 and v2 history intact."""
    draft = v2.PathDraft.model_validate(example_v2("draft"))
    if os.getenv("ADAPTER_MODE") != "fixture" or os.getenv("LOCAL_HTTP") != "1":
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
        seed(session)
        seed_path(session)
