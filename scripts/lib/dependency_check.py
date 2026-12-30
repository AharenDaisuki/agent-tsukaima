"""Dependency checks for the install scripts.

This module runs in a possibly empty virtual environment, so it uses only the
standard library.
"""

import argparse
import re
import sys
import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def _load_toml(path: Path) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def _deps(package: dict) -> list[str]:
    found = [dep["name"] for dep in package.get("dependencies", [])]
    for group in package.get("dev-dependencies", {}).values():
        found += [dep["name"] for dep in group]
    return found


def prune_list(target: str, lock_path: Path = Path("uv.lock")) -> list[str]:
    """Return the direct dependencies to prune so only `target` and its dependencies remain."""
    packages = {p["name"]: p for p in _load_toml(lock_path)["package"]}
    members = {n for n, p in packages.items() if {"virtual", "editable"} & p["source"].keys()}
    direct = {d for m in members for d in _deps(packages[m])} - members
    if target not in direct:
        sys.exit(f"error: {target} is not a direct dependency in uv.lock.")

    keep: set[str] = set()
    stack = [target]
    while stack:
        name = stack.pop()
        if name not in keep:
            keep.add(name)
            stack += _deps(packages[name])
    return sorted(direct - keep)


def missing_dep(pyproject_path: Path) -> str | None:
    """Return the first declared dependency that is not installed, if any."""
    requirements = _load_toml(pyproject_path)["project"].get("dependencies", [])
    for requirement in requirements:
        name = re.split(r"[^A-Za-z0-9._-]", requirement, maxsplit=1)[0]
        try:
            version(name)
        except PackageNotFoundError:
            return name
    return None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Dependency checks for the install scripts.")
    commands = parser.add_subparsers(dest="command", required=True)
    prune = commands.add_parser("prune-list", help="list direct dependencies to prune")
    prune.add_argument("package")
    missing = commands.add_parser("missing-dep", help="print the first missing dependency")
    missing.add_argument("pyproject", type=Path)

    args = parser.parse_args(argv)
    if args.command == "prune-list":
        print("\n".join(prune_list(args.package)))
    else:
        name = missing_dep(args.pyproject)
        if name is not None:
            print(name)


if __name__ == "__main__":
    main()
