"""A retry reuses the immutable image and refuses a malformed registry digest."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseReceipt(unittest.TestCase):
    def test_ios_app_override_changes_only_its_runtime_entry(self):
        # Capture the prospective transfer at the first AWS command, then stop.
        capture_transfer = """
aws() {
  [[ $1 == sts ]] || return 18
  cp "$work/runtime.env" "$CAPTURE_TRANSFER"
  return 17
}
if [[ $(uname -s) == Darwin ]]; then
  sed() { if [[ $1 == -i ]]; then shift; command sed -i '' "$@"; else command sed "$@"; fi; }
fi
source deploy/publish-api.sh
"""
        original = "A1B2C3D4E5.app.avelius.learner"
        replacement = "F6G7H8I9J0.app.avelius.learner"
        runtime = f"UNRELATED=unchanged\nAVELIUS_IOS_APP_ID={original}\n"
        with tempfile.TemporaryDirectory() as temp:
            capture = Path(temp) / "runtime.env"
            env = dict(os.environ, CAPTURE_TRANSFER=str(capture), PRODUCTION_ENV_FILE=runtime.rstrip(),
                       GITHUB_SHA="HEAD", GITHUB_RUN_ID="1", GITHUB_RUN_ATTEMPT="1", AWS_REGION="example-region",
                       AVELIUS_PRODUCTION_LIVE="0", AVELIUS_ACCOUNTS_ROLLOUT="", OPENAI_REALTIME_API_KEY="",
                       OPENAI_REVIEW_API_KEY="")
            for override, expected in (("", original), (replacement, replacement),
                                       ("invalid\nUNRELATED=changed", None)):
                with self.subTest(override=override):
                    result = subprocess.run(["bash", "-c", capture_transfer], cwd=ROOT,
                                            env=dict(env, AVELIUS_IOS_APP_ID=override), capture_output=True, timeout=5)
                    if expected is None:
                        self.assertEqual(result.returncode, 1)
                        self.assertFalse(capture.exists())
                        self.assertIn(b"Invalid AVELIUS_IOS_APP_ID", result.stderr)
                    else:
                        self.assertEqual(result.returncode, 17, result.stderr.decode())
                        self.assertEqual(capture.read_text(), f"UNRELATED=unchanged\nAVELIUS_IOS_APP_ID={expected}\n")
                        capture.unlink()

    def test_rerun_and_corrupt_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)
            for name, script in {
                "aws": 'if [[ -f "$work/digest" ]]; then cat "$work/digest"; else echo None; fi',
                "docker": '''case "$1" in
  build) echo build >> "$work/builds" ;;
  push) printf 'sha256:%s\\n' "$CONTENT" > "$work/digest" ;;
  *) exit 1 ;;
esac''',
            }.items():
                tool = dest / name
                tool.write_text("#!/usr/bin/env bash\nset -eu\n" + script)
                tool.chmod(0o755)
            original = "a" * 64
            def publish(content):
                return subprocess.run(["bash", "-ec", "source deploy/verified-images.sh; publish_service_image frontend"],
                    cwd=ROOT, env=dict(os.environ, PATH=f"{dest}:{os.environ['PATH']}", registry="example.invalid",
                                      work=temp, GITHUB_SHA="HEAD", CONTENT=content), capture_output=True)
            self.assertEqual(publish(original).returncode, 0)
            self.assertEqual(publish("b" * 64).returncode, 0)
            self.assertEqual((dest / "builds").read_text().splitlines(), ["build"])
            self.assertEqual((dest / "images.env").read_text().splitlines(),
                             ["FRONTEND_IMAGE=example.invalid/avelius/frontend@sha256:" + original] * 2)
            (dest / "digest").write_text("corrupted-digest")
            self.assertNotEqual(publish("c" * 64).returncode, 0)
            self.assertEqual(len((dest / "images.env").read_text().splitlines()), 2)
