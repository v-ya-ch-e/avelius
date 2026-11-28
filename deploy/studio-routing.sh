#!/usr/bin/env bash
# Read-only probes for a running, seeded local Studio stack.
set -euo pipefail
cd "$(dirname "$0")/.."
project=${1:?Pass the disposable project used by studio-stack.sh}
[[ $project =~ ^studio-[a-z0-9-]+$ ]]
export COMPOSE_PROJECT_NAME="$project"
port=${STUDIO_PORT:-58443}
host=studio.localhost
ca=${STUDIO_CA_FILE:-/tmp/$project-studio-ca.crt}
compose=(docker compose -p "$project" -f backend/compose.yaml -f deploy/studio.dev.compose.yaml)
client=(curl --noproxy '*' --silent --show-error --max-time 12 --cacert "$ca" --resolve "$host:$port:127.0.0.1")
base="https://$host:$port"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
path=00000000-0000-0000-0000-0000000003e8
step=00000000-0000-0000-0000-0000000003e9
probe() {
  expected=$1
  route=$2
  shift 2
  code=$("${client[@]}" -D "$tmp/headers" -o "$tmp/body" -w '%{http_code}' "$@" "$base$route")
  if [[ $code != "$expected" ]]; then
    echo "Ingress probe $route returned $code, expected $expected" >&2
    return 1
  fi
}
for route in / /builder/ /paths/ /characters/ /attempts/ "/builder/?path=$path&step=$step"; do
  probe 200 "$route"
  grep -qi '^content-type: text/html' "$tmp/headers"
  grep -qi '^cache-control: no-cache' "$tmp/headers"
done
chunk=$(python3 -c 'import re,sys; print(re.search(r"""src="(/_next/static/[^"]+\.js)""", open(sys.argv[1]).read())[1])' "$tmp/body")
probe 200 "$chunk"
grep -qi 'cache-control: .*immutable' "$tmp/headers"
probe 200 /builder/__next._tree.txt
probe 404 /unknown-studio-page -H "Accept: text/html"
grep -qi "^content-type: text/html" "$tmp/headers"
for route in /v2/unknown /api/unknown /provider/unknown /missing.js; do
  probe 404 "$route" -H "Accept: text/html"
  if grep -qi "^content-type: text/html" "$tmp/headers"; then exit 1; fi
done
for route in /agt /agt/; do
  probe 200 "$route"
  grep -qi '^clear-site-data: "cache"' "$tmp/headers"
done
for route in /_next/static/chunks/absent-123456ab.js /internal/v2/paths/x/steps/y/resolve /internal/v1/voice/turn /docs /health /v2/unknown /webhooks/unknown; do
  probe 404 "$route"
  if grep -qi 'immutable' "$tmp/headers"; then exit 1; fi
done
probe 204 /v1/practice -X OPTIONS -H 'Origin: http://localhost:3000'
grep -qi '^access-control-allow-origin: http://localhost:3000' "$tmp/headers"
for route in /v1/practice /v1/attempts/latest /v2/studio/paths /v2/studio/characters "/v2/studio/paths/$path/draft" "/v2/paths/$path/progress?publication_id=$path" "/v2/studio/paths/$path/steps/$step/stats?publication_id=$path"; do
  probe 401 "$route"
  grep -qi '^content-type: application/json' "$tmp/headers"
  grep -qi '^cache-control: .*no-store' "$tmp/headers"
done
probe 401 /assets/mara-v1.svg
token=$("${compose[@]}" exec -T cases python - --subject routing-fixture --role educator --fixture --case 00000000-0000-0000-0000-000000000001 --path "$path" < backend/tools/demo_token.py)
printf 'Authorization: Bearer %s\n' "$token" > "$tmp/auth-header"
unset token
probe 200 /assets/mara-v1.svg -H "@$tmp/auth-header"
grep -qi "^content-type: image/svg+xml" "$tmp/headers"
probe 200 /v2/studio/paths -H "@$tmp/auth-header"
python3 -c 'import json,sys; assert any(row["path_id"] == sys.argv[2] for row in json.load(open(sys.argv[1]))["paths"])' "$tmp/body" "$path"

# Exercise the private resolver from Encounters through Caddy with TLS checking.
"${compose[@]}" exec -T encounters python - "$path" "$step" <<'PY'
import os, sys
import httpx
url = f"{os.environ['CASES_URL']}/internal/v2/paths/{sys.argv[1]}/steps/{sys.argv[2]}/resolve"
with httpx.Client(trust_env=False) as client:
    assert client.post(url, json={"draft_revision": 1}).status_code == 401
    response = client.post(url, json={"draft_revision": 1}, headers={"Authorization": "Bearer " + os.environ["SERVICE_TOKEN"]})
    # The seeded assignment may already have been edited since the smoke began.
    assert response.status_code in (200, 409), response.status_code
PY
learner=$("${compose[@]}" exec -T cases python - --subject release-read --role learner --fixture --case 00000000-0000-0000-0000-000000000001 < backend/tools/demo_token.py)
printf '%s' "$learner" | "${compose[@]}" exec -T -e SSL_CERT_FILE=/srv/backend/encounters/.venv/lib/python3.12/site-packages/certifi/cacert.pem encounters python -c "$(< deploy/verify_serving.py)" https://studio.localhost v2
"${compose[@]}" exec -T worker python -m app.worker --check
echo "Studio routing, scoped read, private TLS and worker probes passed."
