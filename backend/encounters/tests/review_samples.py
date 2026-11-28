"""Fictional exchanges and authored rubric used by review contract tests."""
from uuid import UUID

from avelius_contracts.examples import example
from avelius_contracts.models import Objective

from app.interfaces import AssessableTurn, ReviewInput

ATTEMPT_ID = UUID(int=1001)
OPEN = "What does a typical week look like for you?"
CLOSED = "Is it hard to keep to a routine?"
ANSWER = "My shifts change from week to week."
AMBIGUOUS = "Usually."
CLARIFY = "How many doses did you miss in the last seven days?"
ACCOUNT = "I missed three doses in the last seven days."
SUMMARY = "So you missed three doses because your shifts change. Is that right?"


def rubric():
    first = Objective.model_validate(example("bundle")["objectives"][0])
    clarify = Objective(
        id=UUID(int=22),
        public_focus="Clarify an ambiguous statement about the routine.",
        demonstrated="Follow up an ambiguous statement with a specific question about its meaning.",
        partly_demonstrated="Notice the ambiguity and ask for more without identifying what needs clarification.",
        fact_ids=[],
    )
    summary = Objective(
        id=UUID(int=23),
        public_focus="Summarize the account and invite correction.",
        demonstrated="Summarize her account in her own terms and ask whether it is accurate.",
        partly_demonstrated="Provide a grounded summary or invite correction without completing both.",
        fact_ids=[],
    )
    return [first, clarify, summary]


def review_input(*lines, revision=1, objectives=None):
    turns = [AssessableTurn(UUID(int=100+index), speaker, index*1500, text)
             for index, (speaker, text) in enumerate(lines)]
    return ReviewInput(ATTEMPT_ID, revision, objectives if objectives is not None else rubric(), turns)


def full_exchange():
    return review_input(("student", OPEN), ("patient", ANSWER), ("patient", AMBIGUOUS),
                        ("student", CLARIFY), ("patient", ACCOUNT), ("student", SUMMARY))
