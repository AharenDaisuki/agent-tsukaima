"""Load `.env` without overriding variables that are already set."""

import os
from pathlib import Path

from dotenv import dotenv_values

from tsukaima.paths import find_checkout


def load_env(start: Path | None = None) -> None:
    """Read the nearest `.env` file. Empty values are ignored."""
    path = _find_env(start or Path.cwd())
    if path is None:
        return
    for key, value in dotenv_values(path).items():
        if not key or value is None or value == "":
            continue
        os.environ.setdefault(key, value)


def _find_env(start: Path) -> Path | None:
    current = start.resolve()
    for candidate in [current, *current.parents]:
        env = candidate / ".env"
        if env.is_file():
            return env
    checkout = find_checkout()
    if checkout is not None:
        env = checkout / ".env"
        if env.is_file():
            return env
    return None
