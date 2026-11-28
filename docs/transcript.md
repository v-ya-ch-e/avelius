# Transcript and delivery

`app.reconciliation.reconcile` merges client captions, authenticated adapter turns and provider finals under application turn UUIDs. The store passes the prior rows and a sequence of source observations. Use `snapshot=True` for a complete replacement transcript. The returned ambiguity flag indicates that at least one provider entry could not be assigned to an existing turn with confidence. Native timestamps have one-second precision, so speaker, time, order and neighboring confirmed IDs constrain keyless matches.

Debrief and Studio share `public_turns`. They see chronological turns, provisional labels and the confirmed spoken part of an interrupted reply. A pending approved reply has no public text. Review uses `assessable_turns`, which slices each final turn at its verified Unicode code-point boundary. Revisions can remove evidence if corrected words cease to align with the recorded delivery.
