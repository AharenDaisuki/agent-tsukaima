"""Measure media duration with ffprobe."""

import shutil
import subprocess
from pathlib import Path

from tsukaima.base import ContractError
from tsukaima.timeline import MS_PER_SEC


def probe_duration_ms(path: Path) -> int:
    """Return the duration of `path` in milliseconds, rounded to the nearest integer."""
    binary = shutil.which("ffprobe")
    if binary is None:
        raise ContractError("ffprobe is required to measure speech duration")
    result = subprocess.run(
        [
            binary,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise ContractError(f"could not measure duration of {path}: {result.stderr.strip()}")
    seconds = float(result.stdout.strip())
    if seconds <= 0:
        raise ContractError(f"audio duration must be positive: {path}")
    return max(1, round(seconds * MS_PER_SEC))
