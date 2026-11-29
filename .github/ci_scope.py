"""Select component verification and identify production inputs that supersede a release."""

import argparse
import hashlib
import os
import subprocess
from pathlib import Path


def release_input(path):
    if path.lower().endswith(".md") or ".test." in Path(path).name:
        return False
    if path.startswith(("backend/cases/tests/", "backend/encounters/tests/", "frontend-case-studio/tests/")):
        return False
    if path.startswith("frontend-case-studio/"):
        source = path.removeprefix("frontend-case-studio/")
        return source.startswith(("src/", "public/")) or source in {
            "package.json", "package-lock.json", ".npmrc", "tsconfig.json", "next.config.ts",
            "postcss.config.mjs", "Dockerfile", ".dockerignore",
        }
    return path.startswith(("backend/cases/", "backend/encounters/", "backend/contracts/")) or path in {
        "backend/.dockerignore", "deploy/Caddyfile", "deploy/compose.yaml", "deploy/production-live.env",
    }


def image_key(service, revision):
    # Include Git modes, names and full blob identities. Documentation and test
    # changes must not invalidate another service's application image.
    paths = (["frontend-case-studio"] if service == "frontend" else
             ["backend/.dockerignore", "backend/contracts", f"backend/{service}"])
    entries = subprocess.check_output(["git", "ls-tree", "-rz", revision, "--", *paths]).split(b"\0")
    digest = hashlib.sha256()
    for entry in entries:
        if entry and release_input(os.fsdecode(entry.split(b"\t", 1)[1])):
            digest.update(entry + b"\0")
    return digest.hexdigest()


def scope(paths, manual=False):
    paths = [p for p in paths if not p.lower().endswith(".md")]
    release = manual or any(map(release_input, paths))
    return {
        "test": release or any(p.startswith(("backend/", ".github/", "deploy/")) for p in paths),
        "studio": manual or any(p.startswith(("frontend-case-studio/", "backend/contracts/")) for p in paths),
        "iphone": manual or any(p.startswith(("ios/", "frontend-case-studio/public/design/portraits/")) for p in paths),
        "release": release,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision_range", nargs="?")
    parser.add_argument("--image-key", choices=["cases", "encounters", "frontend"])
    parser.add_argument("--manual", action="store_true")
    parser.add_argument("--release-only", action="store_true")
    args = parser.parse_args()
    if args.image_key:
        if not args.revision_range or args.manual or args.release_only:
            parser.error("image keys require a single Git revision")
        print(image_key(args.image_key, args.revision_range))
        raise SystemExit(0)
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
