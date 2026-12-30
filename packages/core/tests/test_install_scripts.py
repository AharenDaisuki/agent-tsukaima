import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
INSTALL_DIR = ROOT / "scripts" / "install"
DEPENDENCY_CHECK = ROOT / "scripts" / "lib" / "dependency_check.py"

# Matches an interpreter followed by -c, a bare -, or a heredoc.
INLINE_PYTHON = re.compile(
    r"""(?:\bpython[\d.]*|\$\{?\w*PYTHON\w*\}?)"?\s+(?:-c\b|-(?=[\s)]|$)|<<)""",
    re.MULTILINE,
)

FAKE_LOCK = """
[[package]]
name = "app"
source = { editable = "." }
dependencies = [{ name = "alpha" }, { name = "shared" }]
[package.dev-dependencies]
dev = [{ name = "linter" }]

[[package]]
name = "alpha"
source = { registry = "https://example.com" }
dependencies = [{ name = "shared" }]

[[package]]
name = "shared"
source = { registry = "https://example.com" }

[[package]]
name = "linter"
source = { registry = "https://example.com" }
"""


def _python_deps() -> list[tuple[str, str, str]]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    packages = {p["name"]: p for p in lock["package"]}
    names: set[str] = set()
    for member in lock["manifest"]["members"]:
        pkg = packages[member]
        groups = [pkg.get("dependencies", []), *pkg.get("dev-dependencies", {}).values()]
        names.update(dep["name"] for group in groups for dep in group)
    return [(name, packages[name]["version"], f"python/{name}") for name in sorted(names)]


def _node_deps() -> list[tuple[str, str, str]]:
    manifest = json.loads((ROOT / "packages/render/package.json").read_text(encoding="utf-8"))
    deps = {**manifest.get("dependencies", {}), **manifest.get("devDependencies", {})}
    return [
        (name, version, "node/" + name.removeprefix("@").replace("/", "-"))
        for name, version in sorted(deps.items())
    ]


def _doc_rows() -> list[list[str]]:
    lines = (ROOT / "docs/dependencies.md").read_text(encoding="utf-8").splitlines()
    return [
        [cell.strip() for cell in line.strip("|").split("|")] for line in lines if line[:1] == "|"
    ]


@pytest.mark.parametrize(("name", "version", "step"), _python_deps() + _node_deps())
def test_direct_dependency_has_script_and_doc_row(name: str, version: str, step: str) -> None:
    script = INSTALL_DIR / f"{step}.sh"
    assert script.is_file(), f"missing install script for {name}: {script}"

    rows = [row for row in _doc_rows() if row[0] == f"`{name}`"]
    assert len(rows) == 1, f"expected one row for {name} in docs/dependencies.md"
    row = rows[0]
    assert row[1].split()[0] == version, f"outdated version for {name} in docs/dependencies.md"
    assert f"scripts/install/{step}.sh" in row[-1]


def test_every_script_is_wired_and_documented() -> None:
    steps = (ROOT / "scripts/install-all.sh").read_text(encoding="utf-8").split()
    doc = (ROOT / "docs/dependencies.md").read_text(encoding="utf-8")
    for script in sorted(INSTALL_DIR.rglob("*.sh")):
        step = script.relative_to(INSTALL_DIR).with_suffix("").as_posix()
        assert os.access(script, os.X_OK), f"{script} is not executable"
        assert step in steps, f"{step} is missing from scripts/install-all.sh"
        assert f"(../scripts/install/{step}.sh)" in doc, f"{step} is missing from the docs"


def _dependency_check(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(DEPENDENCY_CHECK), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_prune_list_keeps_dependencies_of_target(tmp_path: Path) -> None:
    (tmp_path / "uv.lock").write_text(FAKE_LOCK, encoding="utf-8")
    assert _dependency_check(tmp_path, "prune-list", "alpha").stdout.split() == ["linter"]
    assert _dependency_check(tmp_path, "prune-list", "linter").stdout.split() == [
        "alpha",
        "shared",
    ]


def test_prune_list_rejects_unknown_package(tmp_path: Path) -> None:
    (tmp_path / "uv.lock").write_text(FAKE_LOCK, encoding="utf-8")
    result = _dependency_check(tmp_path, "prune-list", "unknown")
    assert result.returncode == 1
    assert "unknown is not a direct dependency" in result.stderr


def test_missing_dep_reports_first_missing_package(tmp_path: Path) -> None:
    manifest = tmp_path / "pyproject.toml"
    manifest.write_text('[project]\ndependencies = ["pytest>=8"]\n', encoding="utf-8")
    result = _dependency_check(tmp_path, "missing-dep", str(manifest))
    assert result.returncode == 0
    assert result.stdout == ""

    manifest.write_text(
        '[project]\ndependencies = ["pytest>=8", "no-such-package-xyz>=1"]\n', encoding="utf-8"
    )
    result = _dependency_check(tmp_path, "missing-dep", str(manifest))
    assert result.stdout.strip() == "no-such-package-xyz"


def test_shell_scripts_do_not_embed_python() -> None:
    for snippet in ('"$VENV_PYTHON" - "$1" <<\'PY\'', "python3 -c 'pass'", "python <<EOF"):
        assert INLINE_PYTHON.search(snippet)
    for script in sorted((ROOT / "scripts").rglob("*.sh")):
        match = INLINE_PYTHON.search(script.read_text(encoding="utf-8"))
        assert match is None, f"{script} embeds Python; move it to a module in scripts/lib/"
