# Integration tests

Run `uv run --frozen pytest -q tests/integration` from Encounters. Each module builds and starts its own loopback-only Compose project with fresh PostgreSQL storage and the fixture provider. See [smoke evidence and the live exercise](../../../../docs/smoke.md).
