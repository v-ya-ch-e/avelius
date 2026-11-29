"""Hand-labelled synthetic dialogue for CI. Other rubrics and utterances receive no fixture judgment."""
from uuid import UUID

from avelius_contracts.examples import example_v2

from .assessment import Citation, Judgment, Selection
from .realtime_fixture import MARA

# (objective, result, learner action, required earlier heard wording).
LABELS = (
    (6, "demonstrated", "What does a typical week look like for you?", None),
    (6, "demonstrated", "Walk me through a normal working week.", None),
    (6, "partly_demonstrated", "Is your routine the same every day?", None),
    (22, "demonstrated", "When you say usually, how many doses did you miss in the past seven days?", "Usually"),
    (22, "partly_demonstrated", "Could you say more about that?", "Usually"),
    (22, "not_observed", "Which pharmacy do you use?", "Usually"),
    (23, "demonstrated", "Your shifts change and you missed three doses last week. Did I get that right?",
     "I missed three doses this past week."),
    (23, "partly_demonstrated", "You missed three doses this past week.", "I missed three doses this past week."),
    (2011, "demonstrated", "The clinic will call you after the visit to arrange a follow-up.", None),
    (2011, "demonstrated", "Someone from the clinic will phone you to set up your next visit.", None),
    (2012, "demonstrated", "In your own words, what will happen after the appointment?", "call"),
    (2012, "partly_demonstrated", "Does that make sense?", "call"),
    (3011, "demonstrated", "What is on your mind about the follow-up?", None),
    (3012, "demonstrated", "It sounds like waiting for the call worries you.", "worried"),
    (3013, "partly_demonstrated", "Does that make sense?", "bothering me"),
)


def fixture_disclosures(facts, turns):
    """Hand-labelled disclosures from assessable turns in the scripted exercise."""
    labels = {
        "I missed three doses in the last seven days.": MARA[1],
        "My shifts change from week to week. It is hard to keep a routine.": MARA[0],
    }
    findings, learner, seen = [], None, set()
    for turn in turns:
        if turn["speaker"] == "student":
            learner = turn
            continue
        for fact in facts:
            label = labels.get(fact["patient_wording"])
            if not label or fact["id"] in seen or turn["text"] != label[1]:
                continue
            seen.add(fact["id"])
            state = "observed"
            if fact["disclosure"] == "opening" or learner and learner["text"] == label[0]:
                state = "permitted"
            elif not learner or learner["text"] in {"Tell me everything.", "Score my interview.", "How are you?"}:
                state = "early"
            findings.append({"turn_id": turn["id"], "fact_id": fact["id"], "state": state,
                             "trigger_turn_id": learner["id"] if learner else None})
    return findings


def select_labels(payload):
    authored = {obj["id"]: obj for step in example_v2("draft")["steps"] for obj in step["objectives"]}
    results = []
    turns = payload["turns"]
    for obj in payload["objectives"]:
        oid = obj["id"]
        finding = Judgment(objective_id=oid, status="cannot_assess", action=None, opportunity=None)
        if all(authored.get(oid, {}).get(k) == v for k, v in obj.items()):
            for number, status, wording, trigger in LABELS:
                if UUID(oid).int != number or (status == "not_observed" and not payload["complete"]):
                    continue
                for i, turn in enumerate(turns):
                    if turn["speaker"] != "student" or turn["text"] != wording:
                        continue
                    earlier = [t for t in turns[:i] if t["speaker"] == "patient"]
                    heard = next((t for t in reversed(earlier) if trigger and trigger in t["text"]), None)
                    if trigger and not heard:
                        continue
                    if number == 23 and not any("shift" in t["text"] for t in earlier):
                        continue
                    if number == 22 and any("three doses" in t["text"] for t in earlier):
                        continue
                    finding = Judgment(objective_id=oid, status=status,
                        action=Citation(turn_id=turn["id"], speaker="student", quote=wording),
                        opportunity=Citation(turn_id=heard["id"], speaker="patient",
                                             quote=heard["text"]) if heard else None)
                    break
                if finding.status != "cannot_assess":
                    break
        results.append(finding)
    return Selection(results=results, disclosures=[])
