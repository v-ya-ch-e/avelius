"""An immutable SHA keeps its original verified inputs across builds and retries."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ReleaseReceipt(unittest.TestCase):
    def test_rerun_and_corrupt_receipt(self):
        with tempfile.TemporaryDirectory() as name:
            temp = Path(name)
            commands = temp / "bin"
            commands.mkdir()
            for program, script in {
                "aws": r"""
if [[ $1 == s3api ]]; then
  dest="$FAKE_STORE/$6"
  mkdir -p "$(dirname "$dest")"
  (set -o noclobber; cat "${10}" > "$dest")
else
  src=${3/s3:\/\/fixture\//$FAKE_STORE/}
  dst=${4/s3:\/\/fixture\//$FAKE_STORE/}
  mkdir -p "$(dirname "$dst")"
  cp "$src" "$dst"
fi
""",
                "docker": """
if [[ $1 == save ]]; then
  printf '%s' "$CANDIDATE_CONTENT"
elif [[ $3 == *.gz ]]; then
  gzip -dc "$3" > "$RUNNER_TEMP/loaded"
fi
""",
            }.items():
                file = commands / program
                file.write_text("#!/usr/bin/env bash\nset -eu\n" + script)
                file.chmod(0o755)
            sha = "a" * 40
            env = dict(os.environ, PATH=f"{commands}:{os.environ['PATH']}", RUNNER_TEMP=name,
                       GITHUB_SHA=sha, RELEASE_BUCKET="fixture", FAKE_STORE=str(temp / "store"))
            (temp / "smoke-images").mkdir()
            smoke = temp / "smoke-images/smoke-images.tar.gz"
            for run, content in enumerate(["original export", "different Next build"], 1):
                smoke.write_text(content)
                work = temp / str(run)
                work.mkdir()
                subprocess.run(["bash", "-ec", "source deploy/verified-images.sh; select_verified_images"],
                               cwd=ROOT, env=dict(env, work=str(work), release=f"{sha}/{run}-1",
                                                 CANDIDATE_CONTENT=content), check=True, capture_output=True)
                self.assertEqual((temp / "loaded").read_text(), "original export")
                self.assertEqual((work / "smoke-images.tar.gz").read_text(), "original export")
            archive, = (temp / "store").rglob("candidate-images.tar.gz")
            archive.write_bytes(b"corrupted archive")
            work = temp / "broken"
            work.mkdir()
            result = subprocess.run(["bash", "-ec", "source deploy/verified-images.sh; select_verified_images"],
                                    cwd=ROOT, env=dict(env, work=str(work), release=f"{sha}/3-1",
                                                      CANDIDATE_CONTENT="third build"), capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((temp / "loaded").read_text(), "original export")
