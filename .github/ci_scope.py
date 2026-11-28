"""Select component verification and identify production inputs that supersede a release."""

import argparse
import os
import subprocess
from pathlib import Path


def release_input(path):
    if path.startswith(("backend/cases/tests/", "backend/encounters/tests/", "frontend-case-studio/tests/")):
        return False
    if ".test." in Path(path).name:
        return False
    if path.startswith("frontend-case-studio/"):
        source = path.removeprefix("frontend-case-studio/")
        return source.startswith(("src/", "public/")) or source in {
            "package.json", "package-lock.json", ".npmrc", "tsconfig.json", "next.config.ts",
            "postcss.config.mjs", "Dockerfile", ".dockerignore",
        }
    return path.startswith(("backend/cases/", "backend/encounters/", "backend/contracts/")) or path in {
        "backend/.dockerignore",
        "deploy/Caddyfile",
        "deploy/compose.yaml",
        "deploy/api.Caddyfile",
        "deploy/api.compose.yaml",
        "deploy/activate-api.sh",
        "deploy/production-live.env",
        "deploy/release-runtime.sh",
        "deploy/prove-api.sh",
        "deploy/fixture.compose.yaml",
        "deploy/release_smoke.py",
        "backend/postgres/init.sql",
        "deploy/verify_serving.py",
    }


def scope(paths, manual=False):
    paths = [path for path in paths if not path.lower().endswith(".md")]
    workflow = manual or any(path in {".github/workflows/ci.yml", ".github/ci_scope.py"} for path in paths)
    release = manual or any(map(release_input, paths))
    studio_present = Path("frontend-case-studio").is_dir()
    studio_stack = any(path.startswith(("deploy/studio-", "deploy/studio.")) for path in paths)
    candidate = studio_present and (workflow or release or studio_stack or any(
        path.startswith("frontend-case-studio/tests/service/") or path == "frontend-case-studio/playwright.service.config.ts"
        for path in paths
    ))
    shared_client = workflow or any(path.startswith(("backend/contracts/", "design/")) for path in paths)
    database_setup = any(path in {"deploy/initialize_database.py", "deploy/test_database_roles.py"} for path in paths)
    return {
        "test": workflow or candidate or release or database_setup or any(path.startswith("backend/") for path in paths),
        "infrastructure": workflow or candidate or release or any(path.startswith("deploy/") for path in paths),
        "studio": candidate or any(path.startswith(("frontend/", "frontend-case-studio/")) for path in paths)
                 or (shared_client and (studio_present or Path("frontend").is_dir())),
        "iphone": any(path.startswith("ios/") for path in paths) or ((shared_client or candidate) and Path("ios").is_dir()),
        "candidate": candidate,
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
