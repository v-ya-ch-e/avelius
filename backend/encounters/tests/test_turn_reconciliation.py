from dataclasses import replace
from itertools import permutations
from uuid import UUID

import pytest

from app.reconciliation import Observation, assessable_turns, completeness, public_turns, reconcile, verify_playback


def ids():
    numbers = iter(range(1, 99))
    return lambda: UUID(int=next(numbers))


def observation(key="q", *, source="client", revision=1, speaker="student", text="Usually.",
                start_ms=200, prefix=None):
    return Observation(speaker, start_ms, text, key, revision, source, played_prefix=prefix)


def test_arrival_permutations_preserve_final_and_id():
    events = [observation(), observation(text="Usually?", revision=2),
              observation(text="Usually when?", source="final")]
    for order in permutations(events):
        state = []
        allocate = ids()
        for event in order:
            state = reconcile(state, [event], allocate).turns
        assert state[0].id == UUID(int=1)
        assert state[0].text == "Usually when?"
        assert len(state) == 1
        assert assessable_turns(state)[0].text == "Usually when?"
        assert reconcile(state, [events[-1]]).turns == state


def test_provisional_and_approved_are_not_assessable():
    state = reconcile([], [observation(), observation("r", speaker="patient", source="approved")], ids()).turns
    assert [t.speaker for t in public_turns(state)] == ["student"]
    assert not assessable_turns(state)
    assert completeness(state, has_gaps=False, final_received=False) == "partial"


def test_repeated_utterances_use_time_order_and_confirmed_anchors():
    state = reconcile([], [observation("a", start_ms=0), observation("b", start_ms=1500),
                           observation("c", start_ms=1800)], ids()).turns
    final = [observation(None, source="final", start_ms=350), observation("b", source="final", start_ms=1400),
             observation(None, source="final", start_ms=1600)]
    result = reconcile(state, final, snapshot=True)
    assert not result.ambiguous
    assert [r.id for r in result.turns] == [r.id for r in state]
    assert reconcile(result.turns, final, snapshot=True).turns == result.turns
    assert completeness(result.turns, has_gaps=False, final_received=True) == "complete"


def test_ambiguous_final_is_not_guessed_from_words():
    state = reconcile([], [observation("a", start_ms=100), observation("b", start_ms=200)], ids()).turns
    result = reconcile(state, [observation(None, source="final", start_ms=150)])
    assert result.ambiguous and result.turns == state
    assert completeness(result.turns, has_gaps=True, final_received=True) == "partial"


def test_snapshot_withdrawal_removes_public_words_keep_ids():
    state = reconcile([], [observation("a", source="final"), observation("b", source="final", start_ms=5000)], ids()).turns
    result = reconcile(state, [observation("b", source="final", start_ms=5000)], snapshot=True)
    assert len(result.turns) == 2
    assert [r.id for r in public_turns(result.turns)] == [state[1].id]
    assert [r.id for r in assessable_turns(result.turns)] == [state[1].id]


@pytest.mark.parametrize(("correction", "expected"), [("Café 😃 later", "Café 😃"), ("Cafe 😃 first", "")])
def test_unicode_cutoff_after_correction(correction, expected):
    obs = observation("a", source="final", speaker="patient", text="Café 😃 first", prefix="Café 😃")
    state = reconcile([], [obs], ids()).turns
    assert state[0].verified_prefix_chars == 6
    assert public_turns(state)[0].text == "Café 😃"
    result = reconcile(state, [replace(obs, text=correction, revision=2, played_prefix=None)])
    assert result.turns[0].id == state[0].id
    assert [r.text for r in assessable_turns(result.turns)] == ([expected] if expected else [])
    assert [r.text for r in public_turns(result.turns)] == ([expected] if expected else [])


def test_client_cutoff_requires_independent_alignment():
    obs = observation("a", source="final", speaker="patient", text="A full reply", prefix="A full reply")
    row = reconcile([], [obs], ids()).turns[0]
    assert row.delivery == "played"
    cut = verify_playback(row, 100, True, None)
    assert not assessable_turns([cut])
    assert not public_turns([cut])
    cut = verify_playback(cut, 100, True, "A")
    assert assessable_turns([cut])[0].text == "A"
    assert cut.delivery == "partial"
    assert verify_playback(cut, 200, False, "A full").verified_prefix_chars == 1


def test_replay_lower_source_revisions_and_unknown_recognition():
    state = reconcile([], [observation("a", revision=3)], ids()).turns
    assert reconcile(state, [observation("a", revision=2, text="earlier")]).turns == state
    assert public_turns(state)[0].delivery == "unverified"
    final = reconcile(state, [observation("a", source="final")]).turns
    assert assessable_turns(final)


def test_keyless_final_followed_by_delayed_caption_preserves_evidence():
    state = reconcile([], [observation(None, source="final")], ids()).turns
    result = reconcile(state, [observation("live", text="earlier version")])
    assert len(result.turns) == 1 and result.turns[0].id == state[0].id
    assert result.turns[0].source_keys == {"client": "live"}
    assert assessable_turns(result.turns) == assessable_turns(state)


def test_native_second_precision_preserves_finer_live_offsets_and_final_order():
    state = reconcile([], [observation("a", start_ms=100), observation("b", start_ms=700)], ids()).turns
    entries = [observation("a", start_ms=0, source="final"), observation("b", start_ms=0, source="final")]
    assert [t.start_ms for t in reconcile(state, entries, snapshot=True).turns] == [100, 700]
    decreasing = iter([UUID(int=2), UUID(int=1)])
    fresh = reconcile([], entries, lambda: next(decreasing), snapshot=True)
    assert [t.source_keys["final"] for t in fresh.turns] == ["a", "b"]


def test_conflicting_equal_revision_does_not_replace_final_or_provisional():
    for source in ("client", "final"):
        original = observation(source=source)
        state = reconcile([], [original], ids()).turns
        assert reconcile(state, [replace(original, text="conflicting same revision")]).turns == state


def test_unattested_patient_final_cannot_expand_prior_caption():
    early = observation(speaker="patient", text="Yes.")
    state = reconcile([], [early], ids()).turns
    assert public_turns(state)[0].text == "Yes."
    final = reconcile(state, [replace(early, source="final", text="Yes. Unheard suffix.")]).turns
    assert public_turns(final) == [] and assessable_turns(final) == []


def test_snapshot_does_not_reextend_an_independently_confirmed_cutoff():
    final = observation(speaker="patient", source="final", text="One. Two.", prefix="One. Two.")
    row = reconcile([], [final], ids()).turns[0]
    cut = verify_playback(row, 80, True, "One.")
    corrected = reconcile([cut], [replace(final, revision=2)], snapshot=True)
    assert assessable_turns(corrected.turns)[0].text == "One."


def test_ambiguous_change_withholds_only_unresolved_replacements():
    state = reconcile([], [observation("a", source="final", start_ms=0),
                           observation("b", source="final", start_ms=130),
                           observation("c", source="final", start_ms=5000)], ids()).turns
    final = [observation(None, source="final", revision=2, start_ms=100),
             observation("c", source="final", revision=2, start_ms=5000)]
    result = reconcile(state, final, snapshot=True)
    assert result.ambiguous
    assert [r.id for r in assessable_turns(result.turns)] == [state[-1].id]


def test_key_cannot_switch_speakers():
    state = reconcile([], [observation()], ids()).turns
    result = reconcile(state, [observation(speaker="patient")])
    assert result.ambiguous and result.turns == state


def test_adapter_pending_student_only_displays_client_observed_caption():
    row = reconcile([], [observation(source="adapter", text="private pending input")], ids()).turns
    assert not public_turns(row)
    row = reconcile(row, [observation(text="actual caption")]).turns
    assert public_turns(row)[0].text == "actual caption"
