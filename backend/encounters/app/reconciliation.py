"""Deterministic turn identity and delivery reconciliation, independent of storage."""
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal, Protocol
from uuid import UUID, uuid4

from avelius_contracts.models import Turn
from app.interfaces import AssessableTurn


class Stored(Protocol):
    id: UUID
    speaker: str
    start_ms: int
    end_ms: int | None
    text: str
    finality: str
    delivery: str
    interrupted: bool
    played_through_ms: int | None
    verified_prefix_chars: int
    source_keys: dict[str, str]
    source_revision: int
    source_state: dict


@dataclass(frozen=True)
class TurnState:
    id: UUID
    speaker: Literal["student", "patient"]
    start_ms: int
    text: str
    end_ms: int | None = None
    finality: str = "provisional"
    delivery: str = "unverified"
    interrupted: bool = False
    played_through_ms: int | None = None
    verified_prefix_chars: int = 0
    source_keys: dict[str, str] = field(default_factory=dict)
    source_revision: int = 0
    source_state: dict = field(default_factory=dict)

    @classmethod
    def read(cls, row: Stored):
        return cls(**{key: getattr(row, key) for key in cls.__dataclass_fields__})


@dataclass(frozen=True)
class Observation:
    speaker: Literal["student", "patient"]
    start_ms: int
    text: str
    key: str | None
    revision: int
    source: Literal["client", "adapter", "approved", "final"]
    interrupted: bool = False
    end_ms: int | None = None
    # None means no new attestation. Empty string explicitly retracts delivery.
    played_prefix: str | None = None


def chronological(rows):
    return sorted(rows, key=lambda row: (row.start_ms, (getattr(row, "source_state", None) or {}).get("final_order", 2**31), row.id))


def _aligned(text: str, prefix: str | None) -> int:
    return len(prefix) if prefix and text.startswith(prefix) else 0


def _delivered(text: str, verified: int) -> str:
    if verified == 0:
        return "unverified"
    return "played" if verified == len(text) else "partial"


def verify_playback(row: TurnState, offset: int, interrupted: bool, prefix: str | None) -> TurnState:
    """Client cutoff can reduce evidence. Only independent alignment can extend it."""
    previous = row.played_through_ms
    if row.interrupted and previous is not None and offset > previous:
        return row
    if previous is not None and offset < previous and not interrupted:
        return row
    if prefix is None and not interrupted:
        verified = row.verified_prefix_chars
    else:
        verified = _aligned(row.text, prefix)
    return replace(row, played_through_ms=offset, interrupted=row.interrupted or interrupted,
                   verified_prefix_chars=verified, delivery=_delivered(row.text, verified))


def _merge(row: TurnState, obs: Observation, final_order: int | None) -> TurnState:
    keys = dict(row.source_keys)
    state = dict(row.source_state)
    revisions = dict(state.get("revisions", {}))
    if obs.source in revisions and obs.revision <= revisions[obs.source]:
        return row
    revisions[obs.source] = obs.revision
    state["revisions"] = revisions
    if obs.key:
        keys[obs.source] = obs.key
    if row.finality == "final" and obs.source != "final":
        return replace(row, source_keys=keys)
    same_source = obs.source in row.source_keys
    if same_source and obs.revision < row.source_revision and (row.finality == "final" or obs.source != "final"):
        return row
    # The public caption may differ from the private text awaiting provider reconciliation.
    if obs.source == "client" and ("adapter" in keys or "approved" in keys):
        state["client_caption"] = obs.text
        return replace(row, source_keys=keys, source_state=state)
    verified = row.verified_prefix_chars
    if obs.speaker == "student" and obs.source == "final":
        verified, delivery = len(obs.text), "captured"
    else:
        previous = row.text[:verified]
        verified = _aligned(obs.text, obs.played_prefix if obs.played_prefix is not None else previous)
        # A final transcript cannot overrule a client-reported playback stop. More words
        # require independent alignment to that specific offset through verify_playback().
        if row.interrupted and row.played_through_ms is not None:
            verified = min(verified, _aligned(obs.text, previous))
        delivery = _delivered(obs.text, verified)
    start = obs.start_ms
    if obs.source == "final" and start % 1000 == 0 and start <= row.start_ms < start + 1000:
        # Native finals round to seconds. Preserve the more precise live offset in that second.
        start = row.start_ms
    if final_order is not None:
        state["final_order"] = final_order
    return replace(row, start_ms=start, end_ms=obs.end_ms, text=obs.text, source_state=state,
                   interrupted=row.interrupted or obs.interrupted or delivery == "partial",
                   source_keys=keys, source_revision=obs.revision,
                   finality="final" if obs.source == "final" else "provisional",
                   verified_prefix_chars=verified, delivery=delivery)


@dataclass(frozen=True)
class Merged:
    turns: list[TurnState]
    ambiguous: bool


def reconcile(prior: Iterable[Stored], observations: Sequence[Observation],
              allocate: Callable[[], UUID] = uuid4, *, snapshot: bool = False) -> Merged:
    """Match explicit IDs first. Bound keyless matches by adjacent anchors and native time precision."""
    before = chronological([TurnState.read(r) for r in prior])
    rows = {r.id: r for r in before}
    aliases = {(r.speaker, key): r.id for r in before for key in r.source_keys.values() if key}
    positions = {r.id: idx for idx, r in enumerate(before)}
    anchors = [aliases.get((o.speaker, o.key)) if o.key else None for o in observations]
    taken = {anchor for anchor in anchors if anchor}
    ambiguous = False
    left = -1
    for i, obs in enumerate(observations):
        if obs.key and (("student" if obs.speaker == "patient" else "patient"), obs.key) in aliases:
            ambiguous = True
            continue
        match = anchors[i] or (aliases.get((obs.speaker, obs.key)) if obs.key else None)
        if not match and obs.source != "final" and obs.key:
            # A delayed caption may be the first keyed observation after a keyless final.
            candidates = [r for r in before if r.finality == "final" and not r.source_keys
                          and r.speaker == obs.speaker and abs(r.start_ms - obs.start_ms) <= 1000]
            if len(candidates) == 1:
                match = candidates[0].id
            elif candidates:
                ambiguous = True
                continue
        if not match and obs.source == "final":
            right = next((positions[a] for a in anchors[i+1:] if a in positions), len(before))
            candidates = [r for r in before[left+1:right] if r.id not in taken and
                          r.speaker == obs.speaker and abs(r.start_ms - obs.start_ms) <= 1000
                          and (not obs.key or "final" not in r.source_keys)]
            if len(candidates) > 1 or right <= left:
                ambiguous = True
                continue
            if candidates:
                match = candidates[0].id
        if match is None:
            match = allocate()
            rows[match] = TurnState(match, obs.speaker, obs.start_ms, "")
        if match in positions:
            left = positions[match]
        taken.add(match)
        rows[match] = _merge(rows[match], obs, i if snapshot else None)
        if obs.key:
            aliases[(obs.speaker, obs.key)] = match
    if snapshot:
        # A replacement final may withdraw an entire turn. Keep its internal UUID/aliases
        # for later corrections, withholding both the previous words and their evidence.
        for old in before:
            if old.finality == "final" and old.id not in taken:
                rows[old.id] = replace(old, text="", verified_prefix_chars=0, delivery="unverified",
                                       finality="provisional")
    return Merged(chronological(rows.values()), ambiguous)


def assessable_turns(rows: Iterable[Stored]) -> list[AssessableTurn]:
    result = []
    for row in chronological(rows):
        if (row.finality == "final" and row.delivery in {"captured", "played", "partial"}
                and 0 < row.verified_prefix_chars <= len(row.text)):
            result.append(AssessableTurn(row.id, row.speaker, row.start_ms,
                                         row.text[:row.verified_prefix_chars]))
    return result


def public_turns(rows: Iterable[Stored]) -> list[Turn]:
    result = []
    for row in chronological(rows):
        if not row.text:
            continue
        body = row.text
        if row.finality == "provisional" and "adapter" in row.source_keys:
            if "client" not in row.source_keys:
                continue
            body = row.source_state.get("client_caption", row.text)
        if row.speaker == "patient":
            if row.verified_prefix_chars:
                body = body[:row.verified_prefix_chars]
            elif row.finality == "final" or row.interrupted or "approved" in row.source_keys or "client" not in row.source_keys:
                continue
        result.append(Turn(id=row.id, start_ms=row.start_ms, end_ms=row.end_ms, speaker=row.speaker,
                           text=body, interrupted=row.interrupted, finality=row.finality,
                           delivery=row.delivery, verified_prefix_chars=row.verified_prefix_chars))
    return result


def completeness(rows: Sequence[Stored], *, has_gaps: bool, final_received: bool) -> str:
    visible = public_turns(rows)
    if not visible:
        return "unavailable"
    if (not final_received or has_gaps or any(row.text and (
        row.finality != "final" or row.delivery not in {"played", "captured"}
    ) for row in rows)):
        return "partial"
    return "complete"
