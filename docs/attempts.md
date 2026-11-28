# Attempt identity and persistence

Encounters owns the attempt, conversation binding, transcript, disclosure records, revision-specific reviews and jobs. The saved pin includes the profile and rubric returned by Cases. A PostgreSQL trigger protects the pin and the provider conversation binding. Public attempt projections derive patient identity, preset, publication number and duration from the stored record. Preview projections include the saved draft revision.

Encounters migrations run as the Encounters role with `alembic upgrade head`. PostgreSQL 17 enforces uniqueness even when a disclosure has a null opening trigger. Attempt deletion cascades to child records.

## Worker and retention

The worker claims due jobs with a 30-second lease and skips rows claimed by another worker. Completion checks lease identity and expiry under lock and commits the result with removal of the job. Review completion also requires the same transcript revision. Transient failure backs off for one, two and four seconds and a fourth failure marks current analysis retryable. Close failure leaves remote closure explicitly unconfirmed. Exhausted finalization settles the evidence available locally.

Set `AVELIUS_RETENTION_DAYS` to 1–90 days (default 7). Production issuance requires the provider to enforce the matching expiry and disable raw audio storage. Local expiry removes attempts and all dependent rows. Expired temporary encrypted join credentials are erased separately.

## Start and retrieve

A learner sends `POST /v1/attempts` with `{"case_id":"00000000-0000-0000-0000-000000000001","expected_version_id":"00000000-0000-0000-0000-000000000002"}` and a UUID `Idempotency-Key` header. A case educator sends `POST /v1/studio/cases/{case_id}/previews` with the same header and `{"draft_revision":1}`. Success returns 201 and the [Attempt response](../backend/contracts/avelius_contracts/fixtures/v1/attempt.json). The published response omits the draft revision. A preview includes it and sets both publication identifiers to null.

Retry a lost Start with the same subject, key and payload. Concurrent identical requests see the winner's current state. Changing a key's input returns 409 `key_reused`. A new deliberate Start uses a fresh key. A stale expected publication yields 409 `version_changed` and the learner reloads Practice. Previewing a stale or incomplete head returns 409 or 422. Cases resolution has a three-second timeout per HTTP operation and a dependency outage returns a safe 503. Replaying a committed Start needs no Cases access.

`GET /v1/attempts/latest` returns `{"attempt":null}` or the learner's most recent ended, connected call. `GET /v1/attempts/{id}` returns `{"attempt":…,"review":null}` until the current revision's analysis is available. The owner and scoped case educators can read a published attempt. Only scoped educators can read a preview. Missing or inaccessible objects return 404. All reads use the stored pin.
