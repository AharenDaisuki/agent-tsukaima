"""Refuse to commit anything under assets/ except test assets. Standard library only.

Usage: asset_guard.py          check staged changes
       asset_guard.py --all    check every tracked and unignored file in the work tree
"""

import os
import subprocess
import sys
from pathlib import PurePosixPath

TEST_ASSETS = ("assets", "test-topic")
EXIT_USAGE = 2


def check_path(path):
    """Return why `path` may not be committed, or None."""
    parts = PurePosixPath(path).parts
    if parts[0].lower() != "assets":
        return None
    if len(parts) > 2 and parts[:2] == TEST_ASSETS:
        return None
    return "only assets/test-topic/ may be committed"


def _git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


def _staged():
    return _git("diff", "--cached", "--name-only", "-z", "--no-renames", "--diff-filter=d")


def _worktree():
    return _git("ls-files", "-z", "--cached", "--others", "--exclude-standard")


def find_problems(paths):
    return [f"  {path}: {reason}" for path in paths if (reason := check_path(path))]


def main(argv):
    if argv not in ([], ["--all"]):
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    names = _worktree() if argv else _staged()
    problems = find_problems(os.fsdecode(name) for name in names.split(b"\0") if name)
    if problems:
        print("These files must stay out of git:", *problems, sep="\n", file=sys.stderr)
        print("Keep business assets outside the repository. See CONTRIBUTING.md.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
