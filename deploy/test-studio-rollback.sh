#!/usr/bin/env bash
# Exercise both release-directory formats with real disposable TLS and services.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
project=studio-rollback-$$
export COMPOSE_PROJECT_NAME=$project
export STUDIO_PORT=${ROLLBACK_PORT:-58444} PUBLIC_HOST=studio.localhost
base=$(mktemp -d)
export STUDIO_CA_FILE="$base/root.crt"
candidate=$base/candidate
previous=$base/prior
maintenance=$base/maintenance
prior_bearer=fixture-predecessor-scope
verify_bearer=fixture-new-issuer
mkdir -p "$candidate" "$previous"
trap 'cd "$root"; deploy/studio-stack.sh "$project" down; rm -rf "$base"' EXIT

deploy/studio-stack.sh "$project"
original=(docker compose -p "$project" -f backend/compose.yaml -f deploy/studio.dev.compose.yaml)
"${original[@]}" config --format json > "$base/model.json"
python3 - "$base" "$root" <<'PY'
import copy, json, pathlib, sys
base, root = map(pathlib.Path, sys.argv[1:])
model = json.loads((base / "model.json").read_text())
services = model["services"]
for service in services.values():
    service.pop("build", None)
    service["pull_policy"] = "never"
for name in ("cases", "encounters"):
    migration = copy.deepcopy(services[name])
    migration.update(command=["alembic", "upgrade", "head"], profiles=["migration"])
    migration.pop("healthcheck", None)
    services["migrate-" + name] = migration
for directory, file, proxy in (("candidate","compose.yaml","Caddyfile"),("prior","api.compose.yaml","api.Caddyfile")):
    for mount in services["frontend"]["volumes"]:
        if mount["target"] == "/etc/caddy/Caddyfile":
            mount["source"] = str(root / "deploy" / proxy)
    (base / directory / file).write_text(json.dumps(model))
    (base / directory / "runtime.env").write_text("PUBLIC_HOST=studio.localhost\n")
    (base / directory / "images.env").touch()
PY
source deploy/release-runtime.sh
# These exact local images were supplied by CI. Registry pull is exercised on EC2.
pull_candidate() { return 0; }
request=(curl --noproxy '*' --silent --show-error --max-time 10 --cacert "$STUDIO_CA_FILE" --resolve "$PUBLIC_HOST:$STUDIO_PORT:127.0.0.1")
verify_serving() {
  if [[ $PWD == "$previous" && $verify_bearer != "$prior_bearer" ]]; then return 1; fi
  local body origin="https://$PUBLIC_HOST:$STUDIO_PORT"
  body=$("${request[@]}" --fail "$origin/") || return 1
  if [[ -f api.compose.yaml ]]; then
    [[ $body == *"The API is online"* ]] || return 1
  else
    [[ $body == *"/_next/static/"* ]] || return 1
  fi
  compose exec -T worker python -m app.worker --check
}
verify_isolated() {
  # Inject a post-start gate failure by asking the real proxy for a missing asset.
  "${request[@]}" --fail -o /dev/null "https://$PUBLIC_HOST:$STUDIO_PORT/_next/static/missing-for-rehearsal.js"
}
(cd "$previous" && verify_bearer=$prior_bearer && compose up -d --wait --wait-timeout 90 && verify_serving)
ln -s "$previous" "$base/current"
cd "$candidate"
cp compose.yaml good-compose.json
python3 - <<'PY'
import json
from pathlib import Path
p = Path("compose.yaml")
m = json.loads(p.read_text())
m["services"]["migrate-cases"]["command"] = ["sh", "-c", "exit 75"]
p.write_text(json.dumps(m))
PY
drained=false touched=false activated=false
if activate_candidate; then echo 'Expected migration gate failure.' >&2; exit 1; fi
[[ $touched == false && $drained == false && $(readlink "$base/current") == "$previous" ]]
(cd "$previous" && verify_bearer=$prior_bearer && verify_serving)
mv good-compose.json compose.yaml
for format in api.compose.yaml compose.yaml; do
  if [[ $format == compose.yaml ]]; then
    cp "$candidate/compose.yaml" "$previous/compose.yaml"
    rm "$previous/api.compose.yaml"
    (cd "$previous" && verify_bearer=$prior_bearer && compose up -d --wait --wait-timeout 90 && verify_serving)
  fi
  activated=false touched=false drained=false
  if activate_candidate; then echo 'Expected post-start gate failure.' >&2; exit 1; fi
  [[ $touched == true && $drained == true && $activated == false ]]
  restore_predecessor
  [[ $(readlink "$base/current") == "$previous" ]]
done
echo 'Migration failure preserved the serving project. Both predecessor formats recovered after post-start failure.'
