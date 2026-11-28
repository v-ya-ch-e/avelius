import re

from avelius_contracts.models import Draft, FieldError

from .assets import PORTRAITS, VOICES


def structural_checks(draft: Draft) -> list[FieldError]:
    """Report all identity/reference errors even when a single removed item has many users."""
    issues = []
    # Bound editable collections as well as the scalar fields constrained by the wire model.
    for name in ("facts", "rules", "objectives"):
        if len(getattr(draft, name)) > 100:
            issues.append(FieldError(path=f"/draft/{name}", code="too_many", message="Use up to 100 items."))
    identities = set()
    for name in ("facts", "rules", "objectives"):
        for index, row in enumerate(getattr(draft, name)):
            if row.id in identities:
                issues.append(FieldError(path=f"/draft/{name}/{index}/id", code="duplicate_id",
                                         message="Use a distinct authored ID."))
            identities.add(row.id)

    def reference(path, value, targets):
        if value not in targets:
            issues.append(FieldError(path=f"/draft/{path}", code="invalid_reference",
                                     message="Select an item in this draft."))

    fact_ids = {fact.id for fact in draft.facts}
    objective_ids = {objective.id for objective in draft.objectives}
    preset_keys = set()
    for i, preset in enumerate(draft.presets):
        if preset.key in preset_keys:
            issues.append(FieldError(path=f"/draft/presets/{i}/key", code="duplicate_key",
                                     message="Keep one definition per preset."))
        preset_keys.add(preset.key)
        for j, key in enumerate(preset.opening_fact_ids):
            reference(f"presets/{i}/opening_fact_ids/{j}", key, fact_ids)
        if preset.private_concern_fact_id is not None:
            reference(f"presets/{i}/private_concern_fact_id", preset.private_concern_fact_id, fact_ids)
    for i, rule in enumerate(draft.rules):
        reference(f"rules/{i}/fact_id", rule.fact_id, fact_ids)
        if rule.objective_id is not None:
            reference(f"rules/{i}/objective_id", rule.objective_id, objective_ids)
    for i, objective in enumerate(draft.objectives):
        for j, key in enumerate(objective.fact_ids):
            reference(f"objectives/{i}/fact_ids/{j}", key, fact_ids)
    return issues


def spoken_words(value: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", value.casefold()))


def composed_of(text: str, phrases: set[str]) -> bool:
    """Match whole authored phrases, allowing punctuation and ordering to change."""
    words = spoken_words(text).split()
    tokens = [p.split() for p in phrases if p]
    reachable = {0}
    for i in range(len(words)):
        if i in reachable:
            for phrase in tokens:
                if words[i:i + len(phrase)] == phrase:
                    reachable.add(i + len(phrase))
    return bool(words) and len(words) in reachable


def playable_checks(draft: Draft) -> list[FieldError]:
    issues = []
    def issue(path, message):
        issues.append(FieldError(path="/draft/" + path, code="not_playable", message=message))

    for key in ("title", "task", "student_brief"):
        if not getattr(draft.lesson, key).strip():
            issue("lesson/" + key, "Complete this public lesson field.")
    if draft.lesson.estimated_minutes <= 0:
        issue("lesson/estimated_minutes", "Enter a positive duration.")
    if not draft.patient.name.strip():
        issue("patient/name", "Enter the patient's name.")
    if draft.patient.portrait_key not in PORTRAITS:
        issue("patient/portrait_key", "Choose a catalogue portrait.")
    if not draft.missing_detail_reply.strip():
        issue("missing_detail_reply", "Enter a reply for unauthored details.")
    if not draft.facts:
        issue("facts", "Author the case facts.")
    if not 2 <= len(draft.objectives) <= 3:
        issue("objectives", "Author two or three observable objectives.")
    labels = set()
    for i, objective in enumerate(draft.objectives):
        label = spoken_words(objective.public_focus)
        if not label or label in labels:
            issue(f"objectives/{i}/public_focus", "Enter a distinct public focus.")
        labels.add(label)
        for key in ("demonstrated", "partly_demonstrated"):
            if not getattr(objective, key).strip():
                issue(f"objectives/{i}/{key}", "Describe the observable evidence.")

    facts = {fact.id: fact for fact in draft.facts}
    for i, fact in enumerate(draft.facts):
        if not fact.truth.strip() or not fact.label.strip():
            for field in ("truth", "label"):
                if not getattr(fact, field).strip():
                    issue(f"facts/{i}/{field}", "Describe the authored fact.")
        if fact.knowledge != "known":
            if not (fact.uncertainty_note or "").strip():
                issue(f"facts/{i}/uncertainty_note", "Describe the limits of the patient's recall.")
            wording = spoken_words(fact.patient_wording)
            if not re.search(r"\b(can t|cannot|couldn t|don t|not sure|unsure|think|maybe|might|possibly|uncertain|not certain|forget|forgot|not remember|no idea|not know)\b", wording):
                issue(f"facts/{i}/patient_wording", "Express the authored limit of recall in patient language.")

    by_fact = {}
    for i, rule in enumerate(draft.rules):
        if rule.fact_id in by_fact:
            issue(f"rules/{i}/fact_id", "Combine alternatives into one disclosure rule.")
        by_fact[rule.fact_id] = rule
        fact = facts.get(rule.fact_id)
        if fact and not fact.patient_wording.strip():
            issue(f"facts/{draft.facts.index(fact)}/patient_wording", "Author what the patient may say.")
        if rule.mode != "opening" and not any(s.strip() for s in rule.suitable_approaches):
            issue(f"rules/{i}/suitable_approaches", "Describe a suitable way to ask.")
        if rule.mode == "opening" and rule.stage != "opening":
            issue(f"rules/{i}/stage", "Place opening permissions at the opening stage.")

    opening_words = {key: spoken_words(facts[key].patient_wording)
                     for key, rule in by_fact.items() if rule.mode == "opening" and key in facts}
    neutral = {"hi", "hello", "usually", "i think so", "i m not sure", "i don t know"}
    # An initial response may precede eligibility. Never release the asked/sensitive wording there.
    for i, rule in enumerate(draft.rules):
        if rule.initial_response:
            allowed = neutral | set(opening_words.values())
            if not composed_of(rule.initial_response, allowed):
                issue(f"rules/{i}/initial_response", "Use neutral or opening-permitted wording.")

    if {p.key for p in draft.presets} != {"reserved", "talkative"}:
        issue("presets", "Define both behavior presets.")
    for i, preset in enumerate(draft.presets):
        if preset.voice_key not in VOICES or VOICES[preset.voice_key]["language"] != draft.language:
            issue(f"presets/{i}/voice_key", "Choose a playable English voice.")
        if not preset.style.strip():
            issue(f"presets/{i}/style", "Describe the patient's delivery.")
        for j, fact_id in enumerate(preset.opening_fact_ids):
            if fact_id not in opening_words:
                issue(f"presets/{i}/opening_fact_ids/{j}", "Use a fact with opening permission.")
        allowed = neutral | {opening_words[k] for k in preset.opening_fact_ids if k in opening_words}
        if not composed_of(preset.opening, allowed):
            issue(f"presets/{i}/opening", "Use neutral wording or wording of the referenced opening facts.")
    return issues
