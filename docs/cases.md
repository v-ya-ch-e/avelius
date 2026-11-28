# Cases service

From `backend/cases`, run `uv run --frozen alembic upgrade head`, then `uv run --frozen python -m app.seed`. The seed creates Mara Weber's first saved revision and preserves any subsequent authoring. The initial case has ID `00000000-0000-0000-0000-000000000001` and has no publication. Its local English voice audition is a fixed synthetic recording of the fictional opening.

The schema owner keeps one head per case. Each saved revision holds the entire version-one document, including both presets and stable authored UUIDs. Each numbered publication points at exactly one saved revision in that case. Both histories are append-only.

## Studio authoring

Send a scoped educator bearer token. `GET /v1/studio/case` returns the seeded case ID, `draft_revision`, whole `draft`, publication-readiness `checks`, and the current `publication` or null. `GET /v1/studio/assets` returns portrait entries with `key,label,url` and voice entries with `key,label,language,sample_url`. Use the returned media URLs on the Cases host with the same bearer token. Learners can retrieve the published portrait.

`PUT /v1/studio/cases/{case_id}/draft` accepts both tabs in one document. For example, start with the returned draft, change its `active_preset` to `"talkative"`, and send `{"base_revision":1,"draft":<edited document>}`. A successful save returns the Studio case with revision 2. The inactive preset retains its authored data. After response loss, reload and compare the complete draft to the submitted document. A concurrent save returns 409 `stale_draft` with `current_revision`; preserve local edits while reloading the head.

Invalid structure and references return 422 `invalid_fields` with submitted-document paths such as `/draft/rules/0/fact_id`. Incomplete drafts can save with blocking `checks`. The educator can audition an opening assembled from neutral wording and the approved patient wording of referenced opening facts. Edit these together when changing the patient's opening. Appraise the meaning of what the patient will say before publishing. Keep each fact's alternative approaches in a single rule. Unknown and uncertain facts require a documented recall limit and patient wording expressing that limit. Learner tokens receive 403 on Studio routes. Cases outside the educator's scope return 404.

## Publications and Practice

Save both tabs before publishing, then use the revision in the response. A scoped educator sends `POST /v1/studio/cases/{case_id}/publications` with `{"draft_revision":1}`. A first publication returns 201. For example,

```json
{"case_id":"00000000-0000-0000-0000-000000000001","version_id":"4b5b8930-3210-4525-b281-150973132b20","version_number":1,"draft_revision":1,"published_at":"2026-11-28T10:00:00Z"}
```

Retrying that revision returns 200 with the original metadata, including after a later publication. Only a new publication moves the current pointer. A stale unpublished revision returns 409 `stale_draft`. Readiness issues return 422 `invalid_draft` and field paths. Publication and pointer changes commit together.

`GET /v1/studio/cases/{case_id}/publications?limit=25` returns `{"items":[],"next_cursor":null}` before publication. Each item has the publication shape above. Pass the returned cursor to continue newest-first history within that case. An invalid cursor or a limit outside 1–100 returns 422.

A scoped learner sends `GET /v1/practice` with no body. Before publication the response is `{"brief":null}`. After publication it carries a public `brief` with the exact version, learner task, public patient card and focus labels. A temporary load error returns 503. A caller without a valid token receives 401. See the [fictional Brief wire example](../backend/contracts/avelius_contracts/fixtures/v1/brief.json).

## Encounters service exchanges

Both routes require the private service bearer. A product token receives 401.

- `POST /internal/v1/cases/{case_id}/resolve` accepts either `{"expected_version_id":"4b5b8930-3210-4525-b281-150973132b20"}` or `{"draft_revision":1}`. It returns a complete selected bundle under the same case lock used by publication. The latter request pins the saved head, with null version ID and number. Two selectors, an empty selector, or an explicit null returns 422. A changed publication returns 409 `version_changed`, a stale preview returns 409 `stale_draft`, and an incomplete preview returns 422 `invalid_draft`. Missing case IDs return 404. [Published bundle](../backend/contracts/avelius_contracts/fixtures/v1/bundle.json) · [Preview bundle](../backend/contracts/avelius_contracts/fixtures/v1/preview_bundle.json)
- `GET /internal/v1/cases/{case_id}/publications/{version_id}/objectives` accepts no body and returns `{"objectives":[{"id":"00000000-0000-0000-0000-000000000006","public_focus":"Invite the patient's account"}]}` for an example single-objective historical publication. The Mara seed has three objectives. Availability begins at publication and persists across subsequent edits and publications. Unknown or mismatched case/publication IDs return 404.

## Path and character authoring

After the additive Cases migration, the same seed command installs a distinct unpublished v2 teaching path (UUID integer 1000), two reusable characters (1011 and 1012) and three steps (1001 to 1003). Seed is insert-only. An edited v1 case and its immutable publications retain their original records. Educators can review and adapt the fictional v2 content before publication.

The assigned path grant authorizes GET/PUT of its draft. To create a scoped path, PUT a draft with base revision zero. Save sends the full ordered document, its base revision, local case content with current revisions, and exact selected character revisions. The server advances the revision of each edited case and the path in one transaction. Unknown references give a 422 field path. Stale paths, cases or characters give 409 and a current revision. Use dedicated character grants to list, create, edit and assign reusable characters. POST creates revision one, and PUT sends the current revision and receives the next one. [V2 contract and examples](v2-contract.md)

## Compiled publications

GET `/v2/studio/paths` returns the signed educator pseudonym, the current path ID when exactly one path is assigned, and authorized rows with title, description, revision status and practice/exam counts. GET `/v2/studio/assets` supplies catalogue labels and choices. A scoped educator creates a reusable character with a client-generated ID and revision one. A repeated identical POST returns the original created revision. The creator can assign or edit the entry. The issuer can share it with another educator via a character grant.

The Studio draft includes `checks` with field paths. To inspect the patient assignment, GET `/v2/studio/paths/{path}/steps/{step}/assignment?draft_revision=N` as an educator. It returns `draft_revision`, the public `brief` and private `actor`. Learner-mode preview returns only the public path. A referenced character edit forces a refresh and a new assignment save before publishing.

Publish commits all step projections and advances the path pointer together. An identical retry looks up the existing result even after later edits. Filter publication history by `draft_revision` to reconcile a lost response or GET `/v2/studio/paths/{path}/publications/{publication_id}` for a known publication. Old pins and private publication metadata remain readable. Learn retrieves only the current publication. The required `publication_id` query on the step brief prevents silently opening a different assignment.

The catalogue reports a working draft when a shared character has advanced since publication. Review each flagged step, save its updated character revision, then publish to advance the learner-facing path. A new starter includes synthetic marker probes only in the local fixture configuration (`LOCAL_HTTP=1` and `ADAPTER_MODE=fixture`). Later seed runs preserve the saved source.
