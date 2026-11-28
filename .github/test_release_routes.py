import os
import subprocess
import tempfile
import unittest
from pathlib import Path


RUNTIME = Path(__file__).resolve().parents[1] / "deploy" / "release-runtime.sh"
PROBE_ID = "00000000-0000-0000-0000-000000000001"
PROGRESS = f"/v2/paths/{PROBE_ID}/progress?publication_id={PROBE_ID}"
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
    /v1/*|/v2/*) printf 401 ;;
    *) return 1 ;;
  esac
}
compose() {
  [[ "$*" == 'exec -T worker python -m app.worker --check' ]] || return 1
  echo worker >> requests
}
verify_serving
"""


class ReleaseRoutes(unittest.TestCase):
    def run_probe(self, manifest, missing=""):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "runtime.env").write_text("PUBLIC_HOST=example.invalid\n")
            (root / manifest).touch()
            result = subprocess.run(
                ["bash", "-c", VERIFY, "verify", str(RUNTIME)], cwd=work,
                env=dict(os.environ, MISSING=missing), check=False, timeout=5)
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

    def test_api_only_predecessor_uses_its_release_routes(self):
        status, routes = self.run_probe("api.compose.yaml")
        self.assertEqual(status, 0)
        self.assertEqual(routes, ["/v1/practice", "/v1/attempts/latest", "/internal/v1/voice/turn", "worker"])
