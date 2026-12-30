import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
GUARD = ROOT / "scripts" / "lib" / "asset_guard.py"
ENV = {
    **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "PYTHONDONTWRITEBYTECODE": "1",
}

spec = importlib.util.spec_from_file_location("asset_guard", GUARD)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def run(repo, *args):
    return subprocess.run(args, cwd=repo, env=ENV, capture_output=True, text=True, check=False)


def git(repo, *args):
    result = run(repo, "git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args)
    assert result.returncode == 0, result.stderr
    return result


def write(repo, path, content=b"text\n"):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)


def check(repo, *args):
    return run(repo, sys.executable, str(GUARD), *args)


@pytest.fixture
def repo(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    result = run(tmp_path, "git", "init", "-q")
    if "not permitted" in result.stderr or "Permission denied" in result.stderr:
        pytest.skip("this sandbox does not allow creating git repositories")
    assert result.returncode == 0, result.stderr
    shutil.copy(ROOT / ".gitignore", tmp_path)
    return tmp_path


@pytest.mark.parametrize(
    "path", ["assets", "assets/other", "assets/other/shared/a.png", "assets/test-topic"]
)
def test_blocks_assets(path):
    [problem] = guard.find_problems([path])
    assert path in problem


def test_allows_other_paths():
    paths = ["assets/test-topic/shared/a.png", "docs/photo.jpg", "fixtures/x/assets/a.png"]
    assert guard.find_problems(paths) == []


def test_blocks_forced_symlink(repo):
    (repo / "assets").mkdir()
    (repo / "assets" / "other").symlink_to("../../elsewhere")
    git(repo, "add", ".")
    assert check(repo).returncode == 0
    assert check(repo, "--all").returncode == 0

    git(repo, "add", "-f", "assets/other")
    for result in (check(repo), check(repo, "--all")):
        assert result.returncode == 1 and "assets/other" in result.stderr


def test_allows_test_assets(repo):
    write(repo, "assets/test-topic/shared/a.png")
    git(repo, "add", ".")
    assert "assets/test-topic/shared/a.png" in git(repo, "ls-files").stdout
    assert check(repo).returncode == 0


def test_allows_deleting_assets(repo):
    write(repo, "assets/other/a.png")
    git(repo, "add", "-f", "assets/other/a.png")
    git(repo, "commit", "-qm", "old")
    git(repo, "rm", "-q", "assets/other/a.png")
    assert check(repo).returncode == 0


def test_installed_hook(repo):
    for name in ("install-hooks.sh", "hooks/pre-commit", "lib/asset_guard.py"):
        (repo / "scripts" / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "scripts" / name, repo / "scripts" / name)
    assert run(repo, "bash", "scripts/install-hooks.sh").returncode == 0
    assert run(repo, "bash", "scripts/install-hooks.sh").returncode == 0

    write(repo, "assets/other/a.png")
    git(repo, "add", "-f", "assets/other/a.png")
    commit = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"]
    result = run(repo, *commit)
    assert result.returncode != 0 and "assets/other/a.png" in result.stderr

    write(repo, ".git/hooks/pre-commit", b"#!/bin/sh\n")
    assert run(repo, "bash", "scripts/install-hooks.sh").returncode == 1
