# Cases service

From `backend/cases`, run `uv run --frozen alembic upgrade head`, then `uv run --frozen python -m app.seed`. The seed creates Mara Weber's first saved revision and preserves any subsequent authoring. The initial case has ID `00000000-0000-0000-0000-000000000001` and has no publication. Its local English voice audition is a fixed synthetic recording of the fictional opening.

The schema owner keeps one head per case. Each saved revision holds the entire version-one document, including both presets and stable authored UUIDs. Each numbered publication points at exactly one saved revision in that case. Both histories are append-only.
