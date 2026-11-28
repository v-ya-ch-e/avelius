from avelius_contracts.models import Draft, FieldError


def structural_checks(draft: Draft) -> list[FieldError]:
    """Report all identity/reference errors even when a single removed item has many users."""
    issues = []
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
