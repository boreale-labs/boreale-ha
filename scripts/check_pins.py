"""Every submodule is on a release (a vX.Y.Z tag of its repository).

main may follow a commit of a library; a release may not. Run by release-gate.yml
on a release pull request once it is labelled. A library whose tags cannot be
listed fails too: nothing says it is on a release.

    python scripts/check_pins.py
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
RELEASE = re.compile(r"^refs/tags/v\d+\.\d+\.\d+(\^\{\})?$")


def git(root: Path, *args: str) -> str:
    """What git prints; an error is raised, never read as an empty answer."""
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=60, check=True)
    return done.stdout


def submodules(root: Path) -> dict[str, tuple[str, str]]:
    """Each submodule's path: the commit it is pinned on, and its repository."""
    pins = {}
    for line in git(root, "ls-tree", "-r", "HEAD").splitlines():
        meta, path = line.split("\t", 1)
        mode, _, sha = meta.split()
        if mode == "160000":
            pins[path] = sha
    if not pins:
        return {}
    listed = git(root, "config", "-f", ".gitmodules", "--get-regexp", r"^submodule\..*\.(path|url)$")
    values = dict(line.split(" ", 1) for line in listed.splitlines())
    urls = {path: values[key[: -len("path")] + "url"] for key, path in values.items() if key.endswith(".path")}
    return {path: (sha, urls[path]) for path, sha in pins.items()}


def released(sha: str, refs: str) -> bool:
    """SHA is what a vX.Y.Z tag of these refs (git ls-remote --tags) points at."""
    lines = (line.split("\t", 1) for line in refs.splitlines())
    return any(commit == sha and RELEASE.match(ref) for commit, ref in lines)


def check(root: Path = ROOT) -> list[str]:
    """What is not on a release, one line each."""
    errors = []
    for path, (sha, url) in submodules(root).items():
        try:
            refs = git(root, "ls-remote", "--tags", url)
        except subprocess.SubprocessError:
            errors.append(f"{path}: the tags of {url} could not be listed")
            continue
        if not released(sha, refs):
            errors.append(f"{path} is on {sha[:12]}, which is no vX.Y.Z tag of {url}")
    return errors


def main() -> int:
    errors = check()
    for error in errors:
        print(f"::error::{error}")
    if not errors:
        print("Every submodule is on a release.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
