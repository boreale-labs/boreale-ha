"""scripts/check_pins.py: a release only takes libraries that are released."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parent.parent

_spec = importlib.util.spec_from_file_location("check_pins", ROOT / "scripts" / "check_pins.py")
check_pins = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_pins)


def git(root: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false"]
    identity += ["-c", "tag.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
    return subprocess.run(
        ["git", "-C", str(root), *identity, *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def repos(tmp_path: Path) -> tuple[Path, Path]:
    """A library, and a repository that pins its first commit."""
    library, app = tmp_path / "library", tmp_path / "app"
    for repo in (library, app):
        repo.mkdir()
        git(repo, "init", "-q")
    git(library, "commit", "-q", "--allow-empty", "-m", "first")
    (app / ".gitmodules").write_text(f'[submodule "look"]\n\tpath = library/look\n\turl = {library}\n')
    git(app, "add", ".gitmodules")
    git(app, "update-index", "--add", "--cacheinfo", f"160000,{git(library, 'rev-parse', 'HEAD')},library/look")
    git(app, "commit", "-q", "-m", "pin")
    return library, app


@pytest.mark.parametrize("annotated", [True, False])
def test_on_a_release(repos: tuple[Path, Path], annotated: bool) -> None:
    library, app = repos
    git(library, "tag", *(["-a", "-m", "1.0.0"] if annotated else []), "v1.0.0")
    assert check_pins.check(app) == []


def test_on_a_commit(repos: tuple[Path, Path]) -> None:
    library, app = repos
    git(library, "tag", "v1.0.0-dev.1")  # a pre-release is not a release
    git(library, "commit", "-q", "--allow-empty", "-m", "second")
    git(library, "tag", "v1.0.0")
    (error,) = check_pins.check(app)
    assert error.startswith("library/look is on ") and "no vX.Y.Z tag" in error


def test_tags_not_listed(repos: tuple[Path, Path]) -> None:
    library, app = repos
    library.rename(library.with_name("moved"))
    (error,) = check_pins.check(app)
    assert "could not be listed" in error


def test_no_submodule(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "first")
    assert check_pins.check(tmp_path) == []


def test_main(monkeypatch, capsys) -> None:
    monkeypatch.setattr(check_pins, "check", lambda: ["library/look is on a commit"])
    assert check_pins.main() == 1
    assert capsys.readouterr().out == "::error::library/look is on a commit\n"
    monkeypatch.setattr(check_pins, "check", list)
    assert check_pins.main() == 0
