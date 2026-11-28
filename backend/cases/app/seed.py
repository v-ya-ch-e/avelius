"""Idempotently seed the fictional Mara case. Run with python -m app.seed."""
from pathlib import Path
from uuid import UUID

from avelius_contracts.models import Draft
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .case_validation import structural_checks
from .db import transaction
from .models import Case, DraftRevision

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


if __name__ == "__main__":
    with transaction() as session:
        seed(session)
