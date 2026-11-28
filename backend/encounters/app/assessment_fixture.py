"""Hand-labelled synthetic dialogue for CI. Other rubrics and utterances receive no fixture judgment."""
from uuid import UUID

from avelius_contracts.examples import example_v2

from .assessment import Citation, Judgment, Selection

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
    return Selection(results=results)
