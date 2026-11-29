"""Bounds shared by publication and the transcript-based disclosure reviewer."""
import json

MAX_DISCLOSURE_RULE_BYTES = 196_608


def _encoded_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


def disclosure_rule_bytes(rules):
    return _encoded_size(rules)


def bounded_disclosure_rules(rules, required_fact_ids):
    """Prefer referenced facts if a retained publication predates the shared limit."""
    ordered = sorted(rules, key=lambda rule: rule["id"] not in required_fact_ids)
    kept, omitted = [], []
    size = 2  # JSON list delimiters.
    for rule in ordered:
        cost = _encoded_size(rule) + bool(kept)
        if size + cost > MAX_DISCLOSURE_RULE_BYTES:
            omitted.append(rule["id"])
            continue
        size += cost
        kept.append(rule)
    return kept, omitted
