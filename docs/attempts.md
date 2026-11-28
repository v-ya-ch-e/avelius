# Attempt identity and persistence

Encounters owns the attempt, conversation binding, transcript, disclosure records, revision-specific reviews and jobs. The saved pin includes the profile and rubric returned by Cases. A PostgreSQL trigger protects the pin and the provider conversation binding. Public attempt projections derive patient identity, preset, publication number and duration from the stored record. Preview projections include the saved draft revision.

Encounters migrations run as the Encounters role with `alembic upgrade head`. PostgreSQL 17 enforces uniqueness even when a disclosure has a null opening trigger. Attempt deletion cascades to child records.

## Worker and retention

The worker claims due jobs with a 30-second lease and skips rows claimed by another worker. Completion checks lease identity and expiry under lock and commits the result with removal of the job. Review completion also requires the same transcript revision. Transient failure backs off for one, two and four seconds and a fourth failure marks current analysis retryable. Close failure leaves remote closure explicitly unconfirmed. Exhausted finalization settles the evidence available locally.

Set `AVELIUS_RETENTION_DAYS` to 1–90 days (default 7). Production issuance requires the provider to enforce the matching expiry and disable raw audio storage. Local expiry removes attempts and all dependent rows. Expired temporary encrypted join credentials are erased separately.
