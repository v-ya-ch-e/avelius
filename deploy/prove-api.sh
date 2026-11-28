#!/usr/bin/env bash
# Run a separate project with the candidate images and disposable credentials.
set -euo pipefail
umask 077
script_dir=$(cd "$(dirname "$0")" && pwd)
images_file=${1:?pass the release images.env}
images_file=$(cd "$(dirname "$images_file")" && pwd)/$(basename "$images_file")
[[ -r $images_file ]]
fixture_sql="$script_dir/fixture-init.sql"
if [[ ! -r $fixture_sql ]]; then
  fixture_sql="$script_dir/../backend/postgres/init.sql"
fi
[[ -r $fixture_sql ]]
# The manifest takes its image references from this release's file.
unset CASES_IMAGE ENCOUNTERS_IMAGE
scratch=$(mktemp -d "${TMPDIR:-/tmp}/avelius-proof-XXXXXXXXXX")
export FIXTURE_INIT_SQL="$scratch/init.sql"
export FIXTURE_SMOKE_PY="$scratch/release_smoke.py"
project=$(basename "$scratch" | tr '[:upper:]' '[:lower:]')
compose() {
  local deadline=$1
  shift
  python3 -c 'import subprocess, sys
try:
    result = subprocess.run(sys.argv[2:], timeout=int(sys.argv[1]))
except subprocess.TimeoutExpired:
    sys.exit("Fixture Compose operation timed out.")
sys.exit(result.returncode)' "$deadline" docker compose -p "$project" \
    --env-file "$images_file" -f "$script_dir/fixture.compose.yaml" "$@"
}
cleanup() {
  local status=$?
  trap - EXIT
  compose 45 down --volumes --remove-orphans --timeout 5 || status=1
  rm -f "$FIXTURE_INIT_SQL" "$FIXTURE_SMOKE_PY" || status=1
  rmdir "$scratch" || status=1
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# S3 downloads inherit the release owner's restrictive umask. The isolated PostgreSQL
# process reads its nonsecret initialization file under the container's own OS user.
install -m 0444 "$fixture_sql" "$FIXTURE_INIT_SQL"
install -m 0444 "$script_dir/release_smoke.py" "$FIXTURE_SMOKE_PY"
compose 20 config --quiet
compose 180 up -d --wait --wait-timeout 80 postgres
for service in cases encounters; do
  compose 75 run --rm --no-deps "$service" alembic upgrade head
done
compose 60 run --rm --no-deps cases python -m app.seed
compose 220 up -d --wait --wait-timeout 200 cases encounters worker
compose 120 run --rm --no-deps proof
