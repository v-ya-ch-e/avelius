# Shared host activation and rollback operations. Caller holds the host lock.
compose() {
  local manifest=compose.yaml
  [[ -f $manifest ]] || manifest=api.compose.yaml
  docker compose --env-file runtime.env --env-file images.env -f "$manifest" "$@"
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

verify_status() {
  local expected=$1 actual
  shift
  actual=$("$@" -o /dev/null -w '%{http_code}') && [[ $actual == "$expected" ]]
}

runtime_value() {
  sed -n "s/^$2=//p" "$1"
}

check_account_release() {
  local accounts signup enrollment ios_app install_url name value pattern
  local https_url='^https://[A-Za-z0-9][A-Za-z0-9._~:/?&=%+#@,-]*$'
  accounts=$(runtime_value runtime.env AVELIUS_ACCOUNTS_ENABLED)
  signup=$(runtime_value runtime.env AVELIUS_SIGNUP_ENABLED)
  enrollment=$(runtime_value runtime.env AVELIUS_ENROLLMENT_OPEN)
  ios_app=$(runtime_value runtime.env AVELIUS_IOS_APP_ID)
  install_url=$(runtime_value runtime.env AVELIUS_IOS_INSTALL_URL)
  [[ -z $ios_app || $ios_app =~ ^[A-Z0-9]{10}\.app\.avelius\.learner$ ]] || return 1
  [[ -z $install_url || $install_url =~ $https_url ]] || return 1
  if [[ $accounts != 1 ]]; then
    [[ $signup != 1 && $enrollment != 1 ]] || return 1
    [[ ! -f $previous/runtime.env ]] || [[ $(runtime_value "$previous/runtime.env" AVELIUS_ACCOUNTS_ENABLED) != 1 ]]
    return
  fi
  for name in AVELIUS_ACCOUNT_SIGNING_KEY AVELIUS_ACCOUNT_PROTECTION_KEY AVELIUS_INVITE_ENCRYPTION_KEY; do
    value=$(runtime_value runtime.env "$name")
    pattern='^[A-Za-z0-9_-]{43}=$'
    if [[ $name == AVELIUS_ACCOUNT_SIGNING_KEY ]]; then pattern='^[A-Za-z0-9+/]{43}=$'; fi
    [[ $value =~ $pattern ]] || return 1
    if [[ -f $previous/runtime.env && $(runtime_value "$previous/runtime.env" AVELIUS_ACCOUNTS_ENABLED) == 1 ]]; then
      [[ $value == "$(runtime_value "$previous/runtime.env" "$name")" ]] || return 1
    fi
  done
  if [[ $signup == 1 || $enrollment == 1 ]]; then
    [[ -f $previous/runtime.env && $(runtime_value "$previous/runtime.env" AVELIUS_ACCOUNTS_ENABLED) == 1 ]] || return 1
    if [[ $(runtime_value runtime.env AVELIUS_VOICE_MODE) == openai ]]; then
      [[ $(runtime_value runtime.env AVELIUS_VOICE_DAILY_CALLS) =~ ^[1-9][0-9]{0,4}$ ]] || return 1
    fi
    if [[ $(runtime_value runtime.env AVELIUS_REVIEW_MODE) == openai ]]; then
      [[ $(runtime_value runtime.env AVELIUS_REVIEW_DAILY_REQUESTS) =~ ^[1-9][0-9]{0,4}$ ]] || return 1
    fi
  fi
}

verify_serving() {
  local host body chunk route ios_app expected_association
  host=$(sed -n 's/^PUBLIC_HOST=//p' runtime.env)
  [[ $host =~ ^[a-z0-9.-]+$ ]] || return 1
  local -a request=(curl --silent --show-error --max-time 10 --resolve "$host:443:127.0.0.1")
  local -a protected=(/v1/practice /v1/attempts/latest)
  local private=/internal/v1/voice/turn
  if [[ -f compose.yaml ]]; then
    local probe_id=00000000-0000-0000-0000-000000000001
    protected=(/v2/studio/paths "/v2/paths/$probe_id" "/v2/paths/$probe_id/progress?publication_id=$probe_id")
    if [[ -f Caddyfile ]] && grep -q 'live-progress' Caddyfile; then
      protected+=("/v2/attempts/$probe_id/live-progress")
    fi
    private="/internal/v2/paths/$probe_id/steps/$probe_id/resolve"
    body=$("${request[@]}" --fail "https://$host/builder/") || return 1
    chunk=$(echo "$body" | sed -n 's/.*src="\(\/_next\/static\/[^"]*\.js\)".*/\1/p' | head -1)
    [[ -n $chunk ]] || return 1
    "${request[@]}" --fail -o /dev/null "https://$host$chunk" || return 1
    if [[ -f Caddyfile ]] && grep -q '/results/' Caddyfile; then
      verify_status 200 "${request[@]}" "https://$host/results/" || return 1
      verify_status 200 "${request[@]}" "https://$host/results/__next._tree.txt" || return 1
      protected+=("/v2/studio/paths/$probe_id/results?publication_id=$probe_id")
    fi
  fi
  for route in "${protected[@]}"; do
    verify_status 401 "${request[@]}" "https://$host$route" || return 1
  done
  verify_status 404 "${request[@]}" -X POST "https://$host$private" || return 1
  if [[ -f Caddyfile ]] && grep -q /join-config.json Caddyfile; then
    verify_status 200 "${request[@]}" "https://$host/join" || return 1
    verify_status 200 "${request[@]}" "https://$host/join.js" || return 1
    body=$("${request[@]}" --fail "https://$host/.well-known/apple-app-site-association") || return 1
    ios_app=$(runtime_value runtime.env AVELIUS_IOS_APP_ID)
    if [[ -n $ios_app ]]; then
      printf -v expected_association '{"applinks":{"details":[{"appIDs":["%s"],"components":[{"/":"/join"}]}]},"webcredentials":{"apps":["%s"]}}' \
        "$ios_app" "$ios_app"
      [[ $body == "$expected_association" ]] || return 1
    else
      [[ $body == *'"applinks"'* ]] || return 1
    fi
    verify_status 404 "${request[@]}" -X POST "https://$host/internal/v2/auth/resolve" || return 1
    if [[ $(runtime_value runtime.env AVELIUS_ACCOUNTS_ENABLED) == 1 ]]; then
      verify_status 401 "${request[@]}" "https://$host/v2/auth/studio/session" || return 1
      verify_status 401 "${request[@]}" "https://$host/v2/learner/courses" || return 1
      compose exec -T encounters python - <<'PY' || return 1
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

request = Request(os.environ["CASES_URL"] + "/internal/v2/auth/resolve", data=b"{}",
                  headers={"Content-Type": "application/json"}, method="POST")
try:
    urlopen(request, timeout=5)
except HTTPError as error:
    raise SystemExit(error.code != 401)
raise SystemExit(1)
PY
    fi
  fi
  compose exec -T worker python -m app.worker --check
}

restore_predecessor() {
  if [[ -n $previous && ( -f $previous/compose.yaml || -f $previous/api.compose.yaml ) ]]; then
    (cd "$candidate" && drain_serving) || echo 'Candidate drain failed; restoring the predecessor.' >&2
    (cd "$previous" && compose up -d --wait --wait-timeout 220 --remove-orphans && open_admissions && verify_serving)
  else
    local host
    host=$(sed -n 's/^PUBLIC_HOST=//p' "$candidate/runtime.env")
    (cd "$maintenance" && PUBLIC_HOST="$host" docker compose -f maintenance.compose.yaml up -d --wait --wait-timeout 90 --remove-orphans) || return 1
    verify_status 503 curl --silent --show-error --max-time 10 --resolve "$host:443:127.0.0.1" "https://$host/"
  fi
}

activate_candidate() {
  check_account_release || { echo 'Account rollout settings or rollback prerequisites are invalid.' >&2; return 1; }
  compose config --quiet || return 1
  compose pull --quiet cases encounters frontend || return 1
  compose run --rm --no-deps migrate-cases || return 1
  compose run --rm --no-deps migrate-encounters || return 1
  compose run --rm --no-deps cases python -m app.seed || return 1
  drained=true
  drain_serving || return 1
  touched=true
  compose up -d --wait --wait-timeout 220 --remove-orphans cases encounters worker frontend || return 1
  open_admissions && verify_serving || return 1
  ln -sfn "$candidate" "$base/next" && mv -Tf "$base/next" "$base/current" || return 1
  activated=true
}
