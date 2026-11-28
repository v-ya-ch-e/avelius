# Shared host activation and rollback operations. Caller holds the host lock.
compose() {
  local manifest=compose.yaml
  [[ -f $manifest ]] || manifest=api.compose.yaml
  docker compose --env-file runtime.env --env-file images.env -f "$manifest" "$@"
}

pull_candidate() {
  compose pull --quiet cases encounters frontend
}

drain_serving() {
  # The original v1 image predates relay admission and has no drain helper.
  if compose ps --status running --services | grep -qx encounters; then
    compose exec -T encounters python -c 'from importlib.util import find_spec; from runpy import run_module; find_spec("app.drain") and run_module("app.drain", run_name="__main__")'
  fi
}

open_admissions() {
  compose exec -T encounters python -c 'from pathlib import Path; Path("/tmp/avelius-draining").unlink(missing_ok=True)'
}

verify_serving() {
  local host route code body chunk
  host=$(sed -n 's/^PUBLIC_HOST=//p' runtime.env)
  [[ $host =~ ^[a-z0-9.-]+$ ]] || return 1
  local -a request=(curl --silent --show-error --max-time 10 --resolve "$host:443:127.0.0.1")
  for route in /v1/practice /v1/attempts/latest; do
    code=$("${request[@]}" -o /dev/null -w '%{http_code}' "https://$host$route") && [[ $code == 401 ]] || return 1
    # Consume the release verifier through stdin, keeping it off the command line.
    code=$(printf 'Authorization: Bearer %s\n' "$verify_bearer" | "${request[@]}" --header @- -o /dev/null -w '%{http_code}' "https://$host$route") || return 1
    [[ $code == 200 ]] || return 1
  done
  code=$("${request[@]}" -o /dev/null -w '%{http_code}' "https://$host/internal/v1/voice/turn") && [[ $code == 404 ]] || return 1
  if [[ -f compose.yaml ]]; then
    body=$("${request[@]}" --fail "https://$host/builder/") || return 1
    chunk=$(echo "$body" | sed -n 's/.*src="\(\/_next\/static\/[^"]*\.js\)".*/\1/p' | head -1)
    [[ -n $chunk ]] || return 1
    "${request[@]}" --fail -o /dev/null "https://$host$chunk" || return 1
    code=$("${request[@]}" -o /dev/null -w '%{http_code}' "https://$host/v2/studio/paths") && [[ $code == 401 ]] || return 1
    compose exec -T encounters python - < "$candidate/probe-media.py" || return 1
  fi
  compose exec -T worker python -m app.worker --check
}

restore_predecessor() {
  if [[ -n $previous && ( -f $previous/compose.yaml || -f $previous/api.compose.yaml ) ]]; then
    (cd "$candidate" && drain_serving) || echo 'Candidate drain failed; restoring the predecessor.' >&2
    (cd "$previous" && verify_bearer=$prior_bearer && compose up -d --wait --wait-timeout 120 --remove-orphans && open_admissions && verify_serving)
  else
    local host code
    host=$(sed -n 's/^PUBLIC_HOST=//p' "$candidate/runtime.env")
    (cd "$maintenance" && PUBLIC_HOST="$host" docker compose -f maintenance.compose.yaml up -d --wait --wait-timeout 90 --remove-orphans) || return 1
    code=$(curl --silent --show-error --max-time 10 --resolve "$host:443:127.0.0.1" -o /dev/null -w '%{http_code}' "https://$host/")
    [[ $code == 503 ]]
  fi
}

activate_candidate() {
  compose config --quiet || return 1
  pull_candidate || return 1
  compose run --rm --no-deps migrate-cases || return 1
  compose run --rm --no-deps migrate-encounters || return 1
  compose run --rm --no-deps cases python -m app.seed || return 1
  drained=true
  drain_serving || return 1
  touched=true
  compose up -d --wait --wait-timeout 120 --remove-orphans cases encounters worker frontend || return 1
  open_admissions && verify_serving && verify_isolated || return 1
  ln -sfn "$candidate" "$base/next" && mv -Tf "$base/next" "$base/current" || return 1
  activated=true
}
