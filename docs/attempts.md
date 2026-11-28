# Attempt identity and persistence

Encounters owns the attempt, conversation binding, transcript, disclosure records, revision-specific reviews and jobs. The saved pin includes the profile and rubric returned by Cases. A PostgreSQL trigger protects the pin and the provider conversation binding. Public attempt projections derive patient identity, preset, publication number and duration from the stored record. Preview projections include the saved draft revision.

Encounters migrations run as the Encounters role with `alembic upgrade head`. PostgreSQL 17 enforces uniqueness even when a disclosure has a null opening trigger. Attempt deletion cascades to child records.
