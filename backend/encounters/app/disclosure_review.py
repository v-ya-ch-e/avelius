"""Validate revision-bound semantic observations of patient disclosures."""
from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Excerpt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn_id: str
    quote: str


class DisclosureJudgment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact_id: str
    state: Literal["permitted", "early", "observed"]
    patient: Excerpt
    trigger: Excerpt | None


DISCLOSURE_INSTRUCTIONS = """
Check the pinned actor_fact_rules against the actual spoken conversation before scoring.
For each fact the patient actually revealed, report at most its first disclosure. Match its
meaning, including natural paraphrases and statements using different words or a different
number form. Require a short exact patient excerpt which establishes the disclosure in context.
For a permitted disclosure, apply the authored knowledge, disclosure conditions, approaches and
boundaries. For a fact whose rule requires a question, cite the earlier qualifying learner turn
with a short exact excerpt. An opening fact can be volunteered within its boundaries.
Mark early when a fact was revealed without a qualifying approach or violated a boundary. If a
learner turn prompted the premature response, cite that turn. If the fact was disclosed but its
permission is ambiguous, report observed. Omit facts with no supporting speech. A patient
expressing a limit of recall is different from disclosing a detail they do not know. Consider the
order of the exchange. Withhold a judgment when early disclosure created or removed the authored
opportunity. A later learner question cannot earn credit for eliciting an already disclosed fact.
An independent communication action supported by the actual exchange can still receive credit.
"""


def _cite(excerpt, speaker, turns):
    if excerpt is None:
        return None
    turn = turns.get(excerpt.turn_id)
    if (turn and turn["speaker"] == speaker and excerpt.quote.strip()
            and len(excerpt.quote) <= 512 and excerpt.quote in turn["text"]):
        return excerpt.turn_id
    return None


def validated_findings(rules, turns, disclosures):
    """Accept grounded claims only, without persisting speech or hidden facts again."""
    facts = {rule["id"]: rule for rule in rules}
    by_id = {turn["id"]: turn for turn in turns}
    positions = {turn["id"]: index for index, turn in enumerate(turns)}
    counts = Counter(disclosure.fact_id for disclosure in disclosures)
    findings = []
    for disclosure in disclosures:
        fact_id = disclosure.fact_id
        rule = facts.get(fact_id)
        patient = _cite(disclosure.patient, "patient", by_id)
        trigger = _cite(disclosure.trigger, "student", by_id)
        if not rule or counts[fact_id] != 1 or not patient:
            continue
        if disclosure.trigger is not None and (not trigger or positions[trigger] >= positions[patient]):
            continue
        state = disclosure.state
        if state == "permitted" and rule["disclosure"] != "opening" and not trigger:
            state = "observed"
        findings.append({"turn_id": patient, "fact_id": fact_id, "state": state, "trigger_turn_id": trigger})
    return findings


def agreed_findings(first, second):
    """Certify a finding only when both independently cite the same exchange and verdict."""
    candidates = {}
    for finding in (*first, *second):
        key = finding["fact_id"], finding["turn_id"]
        candidates.setdefault(key, []).append(finding)
    results = []
    for group in candidates.values():
        primary = group[0]
        if len(group) == 2 and primary == group[1]:
            results.append(primary)
        else:
            # A grounded possible early disclosure is a reason to withhold affected credit.
            early = next((finding for finding in group if finding["state"] == "early"), None)
            results.append({**(early or primary), "state": "uncertain" if early else "observed"})
    return results


def contaminated(findings, objective, cited):
    fact_ids = objective.get("fact_ids", ())
    return any(finding["state"] in {"early", "uncertain"} and finding["fact_id"] in fact_ids
               and cited.intersection((finding["turn_id"], finding["trigger_turn_id"]))
               for finding in findings)
