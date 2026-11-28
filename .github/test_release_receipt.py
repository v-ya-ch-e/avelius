"""A retry reuses the immutable image and refuses a malformed registry digest."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseReceipt(unittest.TestCase):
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
