# Integration tests

Run `uv run --frozen pytest -q tests/integration` from Encounters. Each module builds and starts its own loopback-only Compose project with fresh PostgreSQL storage and the fixture provider. See [smoke evidence and the live exercise](../../../../docs/smoke.md).

The v2 path suite uses the production routing blocks, a disposable TLS root and scripted PCM. The upgrade suite needs the historical image pair or a pinned baseline checkout. [Upgrade preparation](../../../../docs/v2-upgrade.md)

The production-environment live_smoke dispatch invokes tests.integration.live_probe with synthetic speech, real provider keys and isolated storage. It uses the default review policy from the production live profile. It is outside routine pytest collection.
