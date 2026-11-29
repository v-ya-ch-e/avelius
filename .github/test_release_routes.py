import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


RUNTIME = Path(__file__).resolve().parents[1] / "deploy" / "release-runtime.sh"
PROBE_ID = "00000000-0000-0000-0000-000000000001"
PROGRESS = f"/v2/paths/{PROBE_ID}/progress?publication_id={PROBE_ID}"
LIVE_PROGRESS = f"/v2/attempts/{PROBE_ID}/live-progress"
RESULTS = f"/v2/studio/paths/{PROBE_ID}/results?publication_id={PROBE_ID}"
RESULTS_PAGE = "/results/"
RESULTS_NAVIGATION = "/results/__next._tree.txt"
VERIFY = """
source "$1"
curl() {
  local argument route
  for argument in "$@"; do
    case "$argument" in https://example.invalid/*) route=${argument#https://example.invalid} ;; esac
  done
  printf '%s\n' "$route" >> requests
  case "$route" in
    "$MISSING"|/internal/*) printf 404 ;;
    /builder/) printf '<script src="/_next/static/example.js"></script>' ;;
    /_next/static/example.js) ;;
    /join|/join.js|/results/|/results/__next._tree.txt) printf 200 ;;
    /.well-known/apple-app-site-association) printf '%s' "$IOS_ASSOCIATION" ;;
    /v1/*|/v2/*) printf 401 ;;
    *) return 1 ;;
  esac
}
compose() {
  if [[ "$*" == 'exec -T encounters python -' ]]; then
    cat >/dev/null
    echo private-account-probe >> requests
    return 0
  fi
  [[ "$*" == 'exec -T worker python -m app.worker --check' ]] || return 1
  echo worker >> requests
}
verify_serving
"""


class ReleaseRoutes(unittest.TestCase):
    def run_probe(self, manifest, missing="", accounts=False, live_progress=False, results=False, ios_app="",
                  association='{"applinks":{"details":[]},"webcredentials":{"apps":[]}}'):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "runtime.env").write_text(f"PUBLIC_HOST=example.invalid\nAVELIUS_ACCOUNTS_ENABLED={int(accounts)}\n"
                                              f"AVELIUS_IOS_APP_ID={ios_app}\n")
            (root / manifest).touch()
            if accounts or live_progress or results:
                (root / "Caddyfile").write_text(("/join-config.json\n" if accounts else "") +
                                                ("live-progress\n" if live_progress else "") +
                                                ("/results/\n" if results else ""))
            result = subprocess.run(
                ["bash", "-c", VERIFY, "verify", str(RUNTIME)], cwd=work,
                env=dict(os.environ, MISSING=missing, IOS_ASSOCIATION=association), check=False, timeout=5)
            return result.returncode, (root / "requests").read_text().splitlines()

    def test_current_release_checks_learner_and_studio_before_worker(self):
        status, routes = self.run_probe("compose.yaml")
        self.assertEqual(status, 0)
        self.assertEqual(routes, [
            "/builder/", "/_next/static/example.js", "/v2/studio/paths", f"/v2/paths/{PROBE_ID}",
            PROGRESS, f"/internal/v2/paths/{PROBE_ID}/steps/{PROBE_ID}/resolve", "worker",
        ])

    def test_missing_progress_fails_verification(self):
        status, routes = self.run_probe("compose.yaml", missing=PROGRESS)
        self.assertNotEqual(status, 0)
        self.assertEqual(routes[-1], PROGRESS)

    def test_live_progress_is_required_when_the_proxy_exposes_it(self):
        status, routes = self.run_probe("compose.yaml", missing=LIVE_PROGRESS, live_progress=True)
        self.assertNotEqual(status, 0)
        self.assertEqual(routes[-1], LIVE_PROGRESS)

    def test_student_results_checks_page_navigation_and_authentication(self):
        status, routes = self.run_probe("compose.yaml", results=True)
        self.assertEqual(status, 0)
        self.assertEqual(routes[2:4], [RESULTS_PAGE, RESULTS_NAVIGATION])
        self.assertIn(RESULTS, routes)
        for route in (RESULTS_PAGE, RESULTS_NAVIGATION, RESULTS):
            with self.subTest(route=route):
                status, routes = self.run_probe("compose.yaml", missing=route, results=True)
                self.assertNotEqual(status, 0)
                self.assertEqual(routes[-1], route)

    def test_api_only_predecessor_uses_its_release_routes(self):
        status, routes = self.run_probe("api.compose.yaml")
        self.assertEqual(status, 0)
        self.assertEqual(routes, ["/v1/practice", "/v1/attempts/latest", "/internal/v1/voice/turn", "worker"])

    def test_account_release_probes_association_and_distinct_ingress(self):
        status, routes = self.run_probe("compose.yaml", accounts=True)
        self.assertEqual(status, 0)
        self.assertEqual(routes[-8:], [
            "/join", "/join.js", "/.well-known/apple-app-site-association", "/internal/v2/auth/resolve",
            "/v2/auth/studio/session", "/v2/learner/courses", "private-account-probe", "worker",
        ])

    def test_account_release_requires_a_compatible_predecessor_before_opening_enrollment(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            previous = root / "previous"
            previous.mkdir()
            options = (
                "AVELIUS_ACCOUNTS_ENABLED=1\n"
                f"AVELIUS_ACCOUNT_SIGNING_KEY=+{'A' * 42}=\n"
                f"AVELIUS_ACCOUNT_PROTECTION_KEY=-{'A' * 42}=\n"
                f"AVELIUS_INVITE_ENCRYPTION_KEY=_{'A' * 42}=\n"
            )
            configured = options + "AVELIUS_ENROLLMENT_OPEN=1\n"

            def validate(settings):
                (root / "runtime.env").write_text(settings)
                return subprocess.run(
                    ["bash", "-c", 'source "$1"; previous="$2"; check_account_release',
                     "verify", str(RUNTIME), str(previous)], cwd=work, check=False, timeout=5).returncode

            self.assertEqual(validate(options), 0)
            self.assertNotEqual(validate(configured), 0)
            (previous / "runtime.env").write_text(options)
            self.assertEqual(validate(configured), 0)
            self.assertNotEqual(validate(configured + "AVELIUS_VOICE_MODE=openai\nAVELIUS_VOICE_DAILY_CALLS=unlimited\n"), 0)
            self.assertNotEqual(validate("AVELIUS_ACCOUNTS_ENABLED=0\n"), 0)

    def test_configured_ios_association_requires_both_entitlements_and_join_path(self):
        ios_app = "A1B2C3D4E5.app.avelius.learner"
        association = json.dumps({
            "applinks": {"details": [{"appIDs": [ios_app], "components": [{"/": "/join"}]}]},
            "webcredentials": {"apps": [ios_app]},
        }, separators=(",", ":"))
        status, _ = self.run_probe("compose.yaml", accounts=True, ios_app=ios_app, association=association)
        self.assertEqual(status, 0)

        status, _ = self.run_probe("compose.yaml", accounts=True, ios_app=ios_app)
        self.assertNotEqual(status, 0)
        for response in (association.replace(ios_app, "0000000000.app.avelius.learner"),
                         association.replace('"/join"', '"/different"'),
                         association.replace(f'"apps":["{ios_app}"]', '"apps":[]')):
            with self.subTest(response=response):
                status, routes = self.run_probe("compose.yaml", accounts=True, ios_app=ios_app, association=response)
                self.assertNotEqual(status, 0)
                self.assertEqual(routes[-1], "/.well-known/apple-app-site-association")
