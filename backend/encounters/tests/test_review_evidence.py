from copy import deepcopy
from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.reconciliation import TurnState, assessable_turns
from review_samples import (
    ACCOUNT, AMBIGUOUS, ANSWER, CLOSED, OPEN, full_exchange, review_input, rubric,
)


@pytest.fixture
def service():
    from app import review_evidence
    return review_evidence


def test_positive_feedback_is_scoped_to_authored_rubric(service):
    data = full_exchange()
    review = service.make_review(data, complete=True)
    assert [r.objective_id for r in review.objectives] == [o.id for o in data.objectives]
    assert [r.status for r in review.objectives] == ["demonstrated"] * 3
    assert 0 < len(review.moments) <= 5
    assert review.summary_evidence
    assert review.summary.count(".") == 2
    assert review.moments == sorted(review.moments, key=lambda m: m.at_ms)
    for moment in review.moments:
        turn = next(t for t in data.turns if t.id == moment.excerpt.turn_id)
        assert moment.excerpt.quote in turn.text
        assert moment.at_ms == turn.start_ms


def test_narrow_question_partial_and_sparse_limitations(service):
    review = service.make_review(review_input(("student", CLOSED), ("patient", ANSWER)), complete=False)
    assert review.objectives[0].status == "partly_demonstrated"
    assert review.objectives[0].evidence[0].quote == CLOSED
    assert all(r.status == "cannot_assess" and r.limitation for r in review.objectives[1:])


def test_specific_missed_opportunity_requires_complete_context(service):
    data = review_input(("patient", AMBIGUOUS), ("student", "Which pharmacy do you visit?"))
    complete = service.make_review(data, complete=True)
    missed = complete.objectives[1]
    assert missed.status == "not_observed" and len(missed.evidence) == 2
    assert service.make_review(data, complete=False).objectives[1].status == "cannot_assess"


@pytest.mark.parametrize("statement", ["So you never miss a dose. Is that right?",
                                       "So you never missed three doses, is that right?",
                                       "So you missed five doses in the last seven days, is that right?"])
def test_grounded_summary_checks_what_the_patient_actually_said(service, statement):
    data = review_input(("patient", ACCOUNT), ("student", statement))
    result = service.make_review(data, complete=True).objectives[2]
    assert result.status != "demonstrated"


def test_clinical_information_question_is_not_an_invitation_to_share_an_account(service):
    data = review_input(("student", "How do you know this medicine is safe?"))
    assert service.make_review(data, complete=True).objectives[0].status == "cannot_assess"


def test_authored_criteria_edit_and_empty_moments(service):
    edited = rubric()[0].model_copy(update={"demonstrated": "Ask permission before discussing medication."})
    data = review_input(("student", OPEN), objectives=[edited])
    review = service.make_review(data, complete=True)
    assert review.objectives[0].status == "cannot_assess"
    assert review.moments == []
    assert service.validate_review(data, review.model_dump(mode="json"), complete=True) == review


@pytest.mark.parametrize("mutation", ["wrong_revision", "foreign_turn", "missing_objective", "duplicate_objective",
                                      "extra_objective", "invented_quote", "coaching", "disclosure",
                                      "wrong_absence", "summary", "unsupported_moment", "unheard_unicode"])
def test_untrusted_review_rejected(service, mutation):
    data = full_exchange()
    candidate = service.make_review(data, complete=True).model_dump(mode="json")
    objective = candidate["objectives"][0]
    if mutation == "wrong_revision":
        candidate["transcript_revision"] += 1
    elif mutation == "foreign_turn":
        objective["evidence"][0]["turn_id"] = str(uuid4())
    elif mutation == "missing_objective":
        candidate["objectives"].pop()
    elif mutation == "duplicate_objective":
        candidate["objectives"][1] = deepcopy(objective)
    elif mutation == "extra_objective":
        candidate["objectives"].append(deepcopy(objective))
    elif mutation == "invented_quote":
        objective["evidence"][0]["quote"] += " tell me"
    elif mutation == "coaching":
        objective["explanation"] = "You sounded depressed when you asked that."
    elif mutation == "disclosure":
        candidate["moments"][0]["type"] = "disclosure"
        candidate["moments"][0]["explanation"] = "The patient disclosed a secret."
    elif mutation == "wrong_absence":
        objective["status"] = "not_observed"
    elif mutation == "summary":
        candidate["summary"] = "You correctly diagnosed hypertension. The patient seemed reassured."
    elif mutation == "unsupported_moment":
        candidate["moments"][0]["turn_ids"].append(str(uuid4()))
    elif mutation == "unheard_unicode":
        candidate["summary_evidence"][0]["quote"] += " 💊"
    with pytest.raises(service.InvalidReview):
        service.validate_review(data, candidate, complete=True)


def test_superseded_quote_and_revision(service):
    data = full_exchange()
    candidate = service.make_review(data, complete=True).model_dump(mode="json")
    corrected = replace(data, revision=2, turns=[replace(data.turns[0], text=CLOSED), *data.turns[1:]])
    candidate["transcript_revision"] = 2
    with pytest.raises(service.InvalidReview):
        service.validate_review(corrected, candidate, complete=True)


def test_interrupted_unicode_prefix_round_trip(service):
    text = "Usually 💊. I missed three."
    row = TurnState(uuid4(), "patient", 400, text, finality="final", delivery="partial",
                    interrupted=True, verified_prefix_chars=len("Usually 💊."))
    unplayed = replace(row, id=uuid4(), verified_prefix_chars=0, delivery="unverified")
    data = replace(review_input(), turns=assessable_turns([row, unplayed]))
    review = service.make_review(data, complete=False)
    assert review.summary_evidence[0].quote == "Usually 💊."
    altered = review.model_dump(mode="json")
    altered["summary_evidence"][0]["quote"] = text
    with pytest.raises(service.InvalidReview):
        service.validate_review(data, altered, complete=False)


def test_moment_time_derived_from_exchange_not_candidate(service):
    data = full_exchange()
    expected = service.make_review(data, complete=True)
    proposed = expected.model_dump(mode="json")
    proposed["moments"].reverse()
    for moment in proposed["moments"]:
        moment["at_ms"] = 999999
    assert service.validate_review(data, proposed, complete=True) == expected
    proposed["moments"] = []
    assert service.validate_review(data, proposed, complete=True).moments == []


def test_consumer_opens_same_revision_without_call_side_effects(service):
    data = full_exchange()
    review = service.make_review(data, complete=True)
    api = Mock()
    api.transcript.return_value = data.turns

    def open_exchange(moment):
        turns = api.transcript(data.attempt_id, revision=review.transcript_revision)
        idx = next(i for i, t in enumerate(turns) if t.id == moment.excerpt.turn_id)
        return turns[max(idx - 1, 0):idx + 2]

    adjacent = open_exchange(review.moments[0])
    assert len(adjacent) >= 2 and review.moments[0].excerpt.turn_id in [t.id for t in adjacent]
    api.transcript.assert_called_once_with(data.attempt_id, revision=data.revision)
    assert len(api.mock_calls) == 1
    api.start.assert_not_called()
    api.enqueue.assert_not_called()
    api.issue.assert_not_called()
