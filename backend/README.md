# Local encounter loop

Install Docker with Compose v2 and uv. Each service pins Python 3.12.14. Run the following from the repository root against a disposable development database.

```sh
docker compose -f backend/compose.yaml config --quiet
docker compose -f backend/compose.yaml build cases encounters
docker compose -f backend/compose.yaml up -d --wait postgres
docker compose -f backend/compose.yaml run --rm --no-deps cases alembic upgrade head
docker compose -f backend/compose.yaml run --rm --no-deps encounters alembic upgrade head
docker compose -f backend/compose.yaml up -d --wait cases encounters worker
(cd backend/cases && uv sync --frozen && uv run --frozen pytest -q tests/test_foundation.py)
(cd backend/encounters && uv sync --frozen && uv run --frozen pytest -q tests/test_foundation.py)
```

PostgreSQL initializes the `avelius` database and separate login/schema owners from `postgres/init.sql`. Host tests connect at 127.0.0.1:55432 using either `cases:cases_local` or `encounters:encounters_local`. Override `DATABASE_URL` to select an isolated database for a service. Inside Compose the host is `postgres:5432`. Host Cases and Encounters listen on 127.0.0.1:58001 and :58002. Inside Compose the URLs are `http://cases:8000` and `http://encounters:8000`. These HTTP bindings and the public test credentials in Compose are for local fixture use only.

`GET /health` checks the role, schema and migration table. The worker uses the Encounters image and runs the same startup check. Run one Alembic process per service schema. Both uv projects import the versioned types and fictional examples from [contracts](contracts/README.md).

To isolate host unit tests from the running stack, create a fresh database with `backend/test-db.sh test_local` from the root. For each service, set `DATABASE_URL=postgresql+psycopg://SERVICE:SERVICE_local@127.0.0.1:55432/test_local` with its actual service name. Run `uv run --frozen pytest -q` in each service. Test credentials and token issuance are described in [the access contract](../docs/access.md).
