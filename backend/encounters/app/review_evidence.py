"""Grounded communication feedback for the fictional demo rubric.

A proposed review can select supported moments. Its judgments and coaching must
be traceable to a recognized authored criterion and an observed exchange.
"""
import re
from dataclasses import dataclass
from uuid import uuid5

from avelius_contracts.models import Evidence, Moment, Objective, Result, Review
from pydantic import ValidationError

from .interfaces import AssessableTurn, ReviewInput


class InvalidReview(ValueError):
    """Safe to propagate to the job runner, even when the candidate contains secrets."""


def words(text: str) -> str:
    return " ".join(re.findall(r"[\w']+", text.casefold().replace("’", "'")))


# A changed rubric must match the full criterion pair. A familiar label alone
# cannot authorize a score for a different educator-authored skill.
RUBRICS = {
    ("Ask an open, non-leading question.", "Invite an account with a narrow prompt."): "open",
    ("Invite an account of her routine with an open, non-leading question.",
     "Invite some account of her routine using a narrow or leading prompt."): "open",
    ("Follow up an ambiguous statement with a specific question about its meaning.",
     "Notice the ambiguity and ask for more without identifying what needs clarification."): "clarify",
    ("Summarize her account in her own terms and ask whether it is accurate.",
     "Provide a grounded summary or invite correction without completing both."): "summarize",
}

ROUTINE = re.compile(r"\b(routine|schedule|shift\w*|week|day|tablet\w*|medicine|medication|dose\w*|work)\b")
OPEN = re.compile(r"^(?:what (?:does|is|has|happens)|how (?:do|does|has|have|is|are)|"
                  r"(?:can|could|would) you (?:tell|describe|walk)|tell me|walk me through|describe)\b")
ACCOUNT_TOPIC = re.compile(r"\b(routine|schedule|shifts?|typical|usual|going|manag\w*|experience|"
                           r"week|like for you|take your|taking your|taking the)\b")
NEGATION = re.compile(r"\b(no|not|never|none|without|didn't|don't|haven't|can't|didnt|dont)\b")
NARROW = re.compile(r"^(?:is|are|does|do|did|have|has|can|could|would) (?:it|you|your|there)\b")
AMBIGUOUS = re.compile(r"\b(usually|sometimes|mostly|sort of|kind of|most days|i guess|it varies)\b")
SPECIFIC = re.compile(r"\b(how (?:many|often)|what do you mean|which days|when (?:was|were|did)|"
                      r"any (?:missed|skipped)|(?:miss|skip)(?:ed)? (?:any|a|your|doses))\b")
PROBE = re.compile(r"\b(tell me more|say more|go on|explain|elaborate)\b")
CHECK = re.compile(r"\b(is that (?:right|accurate|correct)|did i (?:get|understand|hear) (?:that|you) "
                   r"(?:right|correctly)|have i (?:got|understood) (?:that|you) (?:right|correctly)|"
                   r"correct me if|anything i missed)\b")
RESTATE = re.compile(r"^(so\b|let me (?:check|summarize)|if i understand|it sounds like|you mentioned|"
                     r"what i(?:'m| am) hearing)")


@dataclass(frozen=True)
class Finding:
    status: str
    explanation: str
    turns: tuple[AssessableTurn, ...] = ()
    moment_type: str | None = None
    title: str | None = None
    limitation: str | None = None


def insufficient(reason: str) -> Finding:
    return Finding("cannot_assess", "There is insufficient evidence to assess this objective.",
                   limitation=reason)


def open_question(turns, complete):
    partial = None
    for turn in turns:
        statement = words(turn.text)
        if turn.speaker != "student" or not ROUTINE.search(statement):
            continue
        if OPEN.search(statement) and ACCOUNT_TOPIC.search(statement) and not re.search(r"\b(?:surely|obviously|don't you|isn't it)\b", statement):
            return Finding("demonstrated", "You invited the patient to describe the routine in their own words.",
                           (turn,), "useful_question", "Inviting an account")
        if NARROW.search(statement) and ACCOUNT_TOPIC.search(statement):
            partial = Finding("partly_demonstrated", "Your question addressed the routine with a narrow prompt.",
                              (turn,), "useful_question", "A narrow question about the routine")
    return partial or insufficient("The available exchange contains no clear invitation to describe the routine.")


def clarify(turns, complete):
    partial = missed = None
    for patient, student in zip(turns, turns[1:]):
        if patient.speaker != "patient" or student.speaker != "student" or not AMBIGUOUS.search(words(patient.text)):
            continue
        question = words(student.text)
        if SPECIFIC.search(question):
            return Finding("demonstrated", "You followed an ambiguous answer with a specific question.",
                           (patient, student), "clarification", "Clarifying an answer")
        if PROBE.search(question):
            partial = Finding("partly_demonstrated", "You asked for more detail after the ambiguous answer.",
                              (patient, student), "clarification", "Asking for more detail")
        elif complete and re.search(r"\b(pharmacy|insurance|appointment|address)\b", question):
            missed = Finding("not_observed", "The next question changed topic after an ambiguous answer.",
                             (patient, student), "missed_follow_up", "An opportunity to clarify")
    return partial or missed or insufficient("There is no assessable ambiguity and specific response to evaluate.")


def summarize(turns, complete):
    partial = None
    patient_turns = []
    for turn in turns:
        statement = words(turn.text)
        if turn.speaker == "patient":
            patient_turns.append(turn)
            continue
        if not patient_turns:
            continue
        # Require a phrase from the patient's words, including a concrete detail;
        # repetitions of generic language cannot establish a grounded summary.
        linked = None
        if RESTATE.search(statement):
            # A check such as "is that right?" does not validate a negated or
            # materially altered restatement. Abstain when polarity is unclear.
            for prior in reversed(patient_turns):
                previous = words(prior.text)
                if bool(NEGATION.search(statement)) != bool(NEGATION.search(previous)):
                    continue
                # Compare quantities immediately governing a counted item. A shared
                # time phrase alone cannot support a changed count of missed doses.
                quantities = r"\b(\d+|one|two|three|four|five|six|seven) (dose|day|tablet|week)s?\b"
                if set(re.findall(quantities, statement)) - set(re.findall(quantities, previous)):
                    continue
                tokens = previous.split()
                detail_phrases = [" ".join(tokens[i:i+3]) for i in range(len(tokens)-2)]
                if any(ROUTINE.search(phrase) and phrase in statement for phrase in detail_phrases):
                    linked = prior
                    break
        checked = CHECK.search(statement)
        if linked and checked:
            return Finding("demonstrated", "You restated a detail from the patient's account and invited correction.",
                           (linked, turn), "clarification", "Checking a summary")
        if linked or checked:
            partial = Finding("partly_demonstrated", "You restated a detail or invited the patient to correct you.",
                              (linked or patient_turns[-1], turn), "clarification", "Checking understanding")
    return partial or insufficient("The available exchange contains no assessable check of the patient's account.")


ASSESSORS = {"open": open_question, "clarify": clarify, "summarize": summarize}


def finding_for(objective: Objective, data: ReviewInput, complete: bool) -> Finding:
    kind = RUBRICS.get((objective.demonstrated.strip(), objective.partly_demonstrated.strip()))
    if kind is None:
        return insufficient("The local reviewer cannot assess the criteria authored for this objective.")
    return ASSESSORS[kind](data.turns, complete)


def cite(turn: AssessableTurn) -> Evidence:
    # Keep the exact observed characters and punctuation, including Unicode.
    return Evidence(turn_id=turn.id, quote=turn.text[:4000])


def grounded_review(data: ReviewInput, complete: bool) -> Review:
    if not data.turns or not any(turn.text.strip() for turn in data.turns):
        raise InvalidReview("No assessable exchange.")
    if len({turn.id for turn in data.turns}) != len(data.turns):
        raise InvalidReview("Ambiguous turn identity.")
    if len({obj.id for obj in data.objectives}) != len(data.objectives):
        raise InvalidReview("Ambiguous objective identity.")
    results, moments = [], []
    for objective in data.objectives:
        finding = finding_for(objective, data, complete)
        evidence = [cite(turn) for turn in finding.turns]
        results.append(Result(objective_id=objective.id, label=objective.public_focus,
                              status=finding.status, explanation=finding.explanation,
                              evidence=evidence, limitation=finding.limitation))
        if finding.moment_type:
            turn = finding.turns[-1]
            moments.append(Moment(
                id=uuid5(data.attempt_id, f"{data.revision}:{objective.id}:{turn.id}"),
                at_ms=turn.start_ms, type=finding.moment_type, title=finding.title,
                explanation=finding.explanation, turn_ids=[t.id for t in finding.turns],
                excerpt=cite(turn), objective_id=objective.id))
    moments.sort(key=lambda m: (m.at_ms, m.id))
    supported = next((r for r in results if r.status == "demonstrated"), None)
    if supported is None:
        supported = next((r for r in results if r.evidence), None)
    if supported:
        closing = {
            "demonstrated": "The cited exchange shows where you used this skill.",
            "partly_demonstrated": "Review the cited wording against the full communication objective.",
            "not_observed": "Consider returning to the patient's wording before changing topic.",
        }
        summary = f"{supported.explanation} {closing[supported.status]}"
        summary_evidence = supported.evidence
    else:
        summary = ("The available turns provide limited evidence for the authored objectives. "
                   "The limitations below identify what could be assessed.")
        summary_evidence = [cite(data.turns[0])]
    return Review(transcript_revision=data.revision, summary=summary, summary_evidence=summary_evidence,
                  objectives=results, moments=moments[:5])


def validate_review(data: ReviewInput, candidate: object, *, complete: bool) -> Review:
    """Validate untrusted output against the rubric and exact evidence from this snapshot."""
    try:
        proposed = Review.model_validate(candidate)
    except ValidationError:
        raise InvalidReview("Invalid review format.") from None
    expected = grounded_review(data, complete)
    # Controlled coaching text also prevents a valid quote from laundering a fabricated
    # disclosure or clinical judgment. Reject additions even when their turn UUIDs exist.
    if (proposed.transcript_revision != data.revision or proposed.summary != expected.summary
            or proposed.summary_evidence != expected.summary_evidence
            or proposed.objectives != expected.objectives):
        raise InvalidReview("Unsupported review evidence or claim.")
    allowed = {m.id: m for m in expected.moments}
    selected = []
    seen = set()
    for moment in proposed.moments:
        grounded = allowed.get(moment.id)
        if grounded is None or moment.id in seen or moment.model_copy(update={"at_ms": grounded.at_ms}) != grounded:
            raise InvalidReview("Unsupported review moment.")
        seen.add(moment.id)
        selected.append(grounded)
    return expected.model_copy(update={"moments": sorted(selected, key=lambda m: (m.at_ms, m.id))})


def make_review(data: ReviewInput, *, complete: bool) -> Review:
    """Fixture adapter and local reviewer for the authored demo criteria."""
    candidate = grounded_review(data, complete)
    return validate_review(data, candidate, complete=complete)
