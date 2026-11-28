"""Select CI jobs and identify changes that supersede a pending backend release."""

import argparse
import os
import subprocess
from pathlib import Path


def release_input(path):
    if path.startswith(("backend/cases/tests/", "backend/encounters/tests/")):
        return False
    return path.startswith(("backend/cases/", "backend/encounters/", "backend/contracts/")) or path in {
        "backend/.dockerignore",
        "deploy/api.Caddyfile",
        "deploy/api.compose.yaml",
        "deploy/activate-api.sh",
    }


def scope(paths, manual=False):
    paths = [path for path in paths if not path.lower().endswith(".md")]
    workflow = manual or any(path in {".github/workflows/ci.yml", ".github/ci_scope.py"} for path in paths)
    release = manual or any(map(release_input, paths))
    shared_client = workflow or any(path.startswith(("backend/contracts/", "design/")) for path in paths)
    database_setup = any(path in {"deploy/initialize_database.py", "deploy/test_database_roles.py"} for path in paths)
    return {
        "test": workflow or release or database_setup or any(path.startswith("backend/") for path in paths),
        "infrastructure": workflow or release or any(path.startswith("deploy/") for path in paths),
        "studio": any(path.startswith(("frontend/", "frontend-case-studio/")) or path in {
            "deploy/Caddyfile", "deploy/compose.yaml", "deploy/studio.dev.compose.yaml",
            "deploy/studio-stack.sh", "deploy/studio-routing.sh", "deploy/studio.fixture.env",
        } for path in paths) or (shared_client and (Path("frontend").is_dir() or Path("frontend-case-studio").is_dir())),
        "iphone": any(path.startswith("ios/") for path in paths) or (shared_client and Path("ios").is_dir()),
        "release": release,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision_range", nargs="?")
    parser.add_argument("--manual", action="store_true")
    parser.add_argument("--release-only", action="store_true")
    args = parser.parse_args()
    if args.manual == bool(args.revision_range):
        parser.error("specify a revision range or --manual")
    paths = []
    if args.revision_range:
        # Include both sides of renames, including moves out of a component.
        data = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z", args.revision_range, "--"])
        paths = [os.fsdecode(path) for path in data.split(b"\0") if path]
    jobs = scope(paths, args.manual)
    if args.release_only:
        print(str(jobs["release"]).lower())
    else:
        for job, selected in jobs.items():
            print(f"{job}={str(selected).lower()}")
