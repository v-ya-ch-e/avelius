# Cases service

From this directory run `uv sync --frozen`, `uv run alembic upgrade head`, `uv run uvicorn app.main:app` and `uv run pytest -q`. See [local configuration](../README.md).

Use `uv run python -m app.legacy_mapping` to dry-run, stage and cut over reviewed legacy-access manifests. See the [legacy account migration runbook](../../docs/account-migration.md).
