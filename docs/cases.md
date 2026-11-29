# Cases service

Run `uv run --frozen alembic upgrade head` and `uv run --frozen python -m app.seed` from the Cases directory.

## Path and character authoring

After migration, `python -m app.seed` installs an unpublished fictional teaching path (UUID integer 1000), two reusable characters (1011 and 1012) and three steps (1001 to 1003). The seed preserves saved edits. An educator with the path grant can review and adapt the content before publishing. [Local services and seed](../backend/README.md)

The assigned path grant authorizes GET/PUT of its draft. To create a scoped path, PUT a draft with base revision zero. Save sends the full ordered document, its base revision, local case content with current revisions, and exact selected character revisions. The server advances the revision of each edited case and the path in one transaction. Unknown references give a 422 field path. Stale paths, cases or characters give 409 and a current revision. Use dedicated character grants to list, create, edit and assign reusable characters. POST creates revision one, and PUT sends the current revision and receives the next one. [V2 contract and examples](v2-contract.md)

## Compiled publications

GET `/v2/studio/paths` returns the signed educator pseudonym, the current path ID when exactly one path is assigned, and authorized rows with title, description, revision status and practice/exam counts. GET `/v2/studio/assets` supplies catalogue labels and choices. A scoped educator creates a reusable character with a client-generated ID and revision one. A repeated identical POST returns the original created revision. The creator can assign or edit the entry. The issuer can share it with another educator via a character grant.

The Studio draft includes `checks` with field paths. To inspect the patient assignment, GET `/v2/studio/paths/{path}/steps/{step}/assignment?draft_revision=N` as an educator. It returns `draft_revision`, the public `brief` and private `actor`. Learner-mode preview returns only the public path. A referenced character edit forces a refresh and a new assignment save before publishing.

Publish commits all step projections and advances the path pointer together. An identical retry looks up the existing result even after later edits. Filter publication history by `draft_revision` to reconcile a lost response. Old pins and private publication metadata remain readable. Learn retrieves only the current publication. Pass the expected `publication_id` when refreshing the path to detect a republish.

The catalogue reports a working draft when a shared character has advanced since publication. Review each flagged step, save its updated character revision, then publish to advance the learner-facing path. The seed includes synthetic privacy probes only on the disposable local stack (`LOCAL_HTTP=1`).
