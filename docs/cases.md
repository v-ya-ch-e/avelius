# Cases service

From `backend/cases`, run `uv run --frozen alembic upgrade head`, then `uv run --frozen python -m app.seed`. The seed creates Mara Weber's first saved revision and preserves any subsequent authoring. The initial case has ID `00000000-0000-0000-0000-000000000001` and has no publication. Its local English voice audition is a fixed synthetic recording of the fictional opening.

The schema owner keeps one head per case. Each saved revision holds the entire version-one document, including both presets and stable authored UUIDs. Each numbered publication points at exactly one saved revision in that case. Both histories are append-only.

## Studio authoring

Send a scoped educator bearer token. `GET /v1/studio/case` returns the seeded case ID, `draft_revision`, whole `draft`, publication-readiness `checks`, and the current `publication` or null. `GET /v1/studio/assets` returns portrait entries with `key,label,url` and voice entries with `key,label,language,sample_url`. Use the returned media URLs on the Cases host with the same bearer token. Learners can retrieve the published portrait.

`PUT /v1/studio/cases/{case_id}/draft` accepts both tabs in one document. For example, start with the returned draft, change its `active_preset` to `"talkative"`, and send `{"base_revision":1,"draft":<edited document>}`. A successful save returns the Studio case with revision 2. The inactive preset retains its authored data. After response loss, reload and compare the complete draft to the submitted document. A concurrent save returns 409 `stale_draft` with `current_revision`; preserve local edits while reloading the head.

Invalid structure and references return 422 `invalid_fields` with submitted-document paths such as `/draft/rules/0/fact_id`. Incomplete drafts can save with blocking `checks`. The educator can audition an opening assembled from neutral wording and the approved patient wording of referenced opening facts. Edit these together when changing the patient's opening. Appraise the meaning of what the patient will say before publishing. Keep each fact's alternative approaches in a single rule. Unknown and uncertain facts require a documented recall limit and patient wording expressing that limit. Learner tokens receive 403 on Studio routes. Cases outside the educator's scope return 404.
