#!/bin/sh
# Create a new isolated PostgreSQL database for one host-run suite/worker.
set -eu
db=${1:?provide a new database name}
case "$db" in
    test_[a-z]*) ;;
    *) echo 'Use a test_ database name.' >&2; exit 2 ;;
esac
case "$db" in *[!a-z0-9_]*) exit 2 ;; esac
cd "$(dirname "$0")"
export PGHOST="${PGHOST:-127.0.0.1}"
export PGPORT="${PGPORT:-${POSTGRES_PORT:-55432}}"
export PGUSER="${PGUSER:-postgres}"
export PGPASSWORD="${PGPASSWORD:-admin_local}"
createdb "$db"
psql -v ON_ERROR_STOP=1 -d "$db" <<SQL
REVOKE ALL ON DATABASE "$db" FROM PUBLIC;
GRANT CONNECT ON DATABASE "$db" TO cases, encounters;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA cases AUTHORIZATION cases;
CREATE SCHEMA encounters AUTHORIZATION encounters;
SQL
for service in cases encounters; do
    (cd "$service" && DATABASE_URL="postgresql+psycopg://${service}:${service}_local@$PGHOST:$PGPORT/$db" uv run --frozen alembic upgrade head)
done
