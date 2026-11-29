#!/usr/bin/env bash
# Start a private, disposable teaching stack using this revision's export and APIs.
set -euo pipefail
cd "$(dirname "$0")/.."
project=${1:?Pass the name of a new disposable Compose project beginning with studio-}
[[ $project =~ ^studio-[a-z0-9-]+$ ]]
export COMPOSE_PROJECT_NAME="$project"
export PUBLIC_HOST=studio.localhost
export STUDIO_PORT=${STUDIO_PORT:-58443}
export STUDIO_CA_FILE=${STUDIO_CA_FILE:-/tmp/$project-studio-ca.crt}
compose=(docker compose -p "$project" -f backend/compose.yaml -f deploy/studio.dev.compose.yaml)

if [[ ${2:-up} == down ]]; then
  "${compose[@]}" down --volumes --remove-orphans
  exit 0
fi
if [[ ${2:-up} != up ]]; then exit 2; fi

# CI and release smoke can provide already-tested images for all three services.
if [[ -z ${FRONTEND_IMAGE:-} ]]; then
  export FRONTEND_IMAGE="$project-frontend"
  docker build -t "$FRONTEND_IMAGE" frontend-case-studio
fi
build=()
if [[ -z ${STUDIO_POSTGRES_IMAGE:-} ]]; then build+=(postgres); fi
if [[ -z ${CASES_IMAGE:-} ]]; then build+=(cases); fi
if [[ -z ${ENCOUNTERS_IMAGE:-} ]]; then build+=(encounters); fi
if (( ${#build[@]} )); then "${compose[@]}" build "${build[@]}"; fi
"${compose[@]}" up -d --no-build --wait --wait-timeout 90 postgres frontend

# Install only the disposable *public* CA in the fixture clients. The issuing
# key remains in this project's Caddy data volume.
downloaded_ca=$(mktemp "${STUDIO_CA_FILE}.XXXXXX")
trap 'rm -f "$downloaded_ca"' EXIT
copied=false
for _ in {1..20}; do
  if "${compose[@]}" cp frontend:/data/caddy/pki/authorities/local/root.crt "$downloaded_ca" 2>/dev/null; then copied=true; break; fi
  sleep 1
done
[[ $copied == true && -s "$downloaded_ca" ]]
recreate=()
# The private clients mount this file. Retain the mount when the CA is unchanged.
if ! cmp -s "$downloaded_ca" "$STUDIO_CA_FILE"; then
  mv -f "$downloaded_ca" "$STUDIO_CA_FILE"
  recreate=(--force-recreate)
fi
for service in cases encounters; do
  "${compose[@]}" run --rm --no-deps "$service" alembic upgrade head
done
"${compose[@]}" run --rm --no-deps cases python -m app.seed
"${compose[@]}" up -d --no-build --wait --wait-timeout 120 "${recreate[@]}" cases encounters worker
echo "Studio fixture ready at https://$PUBLIC_HOST:$STUDIO_PORT. Public CA: $STUDIO_CA_FILE"
