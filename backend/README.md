# Local encounter loop

Install Docker with Compose v2 and uv. Both Python services pin 3.12.14 and install from their own locks. Run these commands from the repository root.

```sh
docker compose -f backend/compose.yaml config --quiet
docker compose -f backend/compose.yaml build cases encounters
docker compose -f backend/compose.yaml up -d --wait postgres
docker compose -f backend/compose.yaml run --rm --no-deps cases alembic upgrade head
docker compose -f backend/compose.yaml run --rm --no-deps encounters alembic upgrade head
docker compose -f backend/compose.yaml run --rm --no-deps cases python -m app.seed
docker compose -f backend/compose.yaml up -d --wait cases encounters worker
```

The seed installs the historical Mara case, two fictional characters and an unpublished practice path. Repeating it preserves saved edits. A team-issued educator token can now read and publish Mara from Studio. Practice first returns a null brief until that publication exists. The fixture voice and review adapters need no provider credentials. See [authentication](../docs/access.md), [token issuance](tools/README.md) and [provider configuration](../docs/voice.md).

| Service | Host address | Address inside Compose |
|---|---|---|
| Cases | http://127.0.0.1:58001 | http://cases:8000 |
| Encounters | http://127.0.0.1:58002 | http://encounters:8000 |
| PostgreSQL | 127.0.0.1:55432 | postgres:5432 |

The PostgreSQL image creates isolated schema owners from `postgres/init.sql` on its first start. The local database is `avelius`. The disposable logins are `cases:cases_local` and `encounters:encounters_local`. Each API's `/health` checks its role, schema and migration table. Run one migration process per schema. The worker runs `python -m app.worker` from the Encounters image. Override `CASES_PORT`, `ENCOUNTERS_PORT` or `POSTGRES_PORT` for different host port mappings. Local fixture settings and credentials are explicit in Compose.

## Service suites and HTTP smoke

Use a fresh disposable database name for each clean verification. The script applies both migration histories. Service tests accept a SQLAlchemy `DATABASE_URL`. Q1 and Q2 each build their own Compose project and seed a separate database, exercising both HTTP services and the worker.

```sh
(cd backend/cases && uv sync --frozen)
(cd backend/encounters && uv sync --frozen)
backend/test-db.sh test_local
(cd backend/cases && DATABASE_URL=postgresql+psycopg://cases:cases_local@127.0.0.1:55432/test_local uv run --frozen pytest -q)
(cd backend/encounters && DATABASE_URL=postgresql+psycopg://encounters:encounters_local@127.0.0.1:55432/test_local uv run --frozen pytest -q)
(cd backend/encounters && uv run --frozen pytest -q tests/integration/test_http_contracts.py)
(cd backend/encounters && uv run --frozen pytest -q -s tests/integration/test_encounter_loop.py)
(cd backend/encounters && uv run --frozen pytest -q -s tests/integration/test_path_loop.py)
```

The smoke prints the publication, attempt, transcript revision and stable turn IDs. [Contract and smoke checks](../docs/smoke.md) · [Versioned wire examples](contracts/README.md)

On a network using a private TLS trust root, pass the host CA bundle to the API image builds as the optional BuildKit secret `build_ca`. The integration harness accepts its path via `AVELIUS_BUILD_CA`. A writable `UV_CACHE_DIR` configures the host package cache.

The path suite exercises Caddy HTTPS and its private TLS resolver, WSS admission, playout, End, background review, Studio, exam and replay. The separate [binary rollback rehearsal](../docs/v2-upgrade.md) also needs the v1 images or a baseline checkout.
