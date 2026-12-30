"""Visual theme shared by all templates. Sizes are in pixels on a 1920x1080 canvas."""

from pathlib import Path
from typing import Any

from pydantic import Field

from tsukaima.base import Contract, ContractError, Text, VersionedContract, read_json

BUILTIN_TRANSITIONS = ("cut", "fade", "slide")


class Colors(Contract):
    background: Text
    panel: Text
    text: Text
    muted: Text
    accent: Text
    secondary: Text
    positive: Text
    negative: Text


class NarrationStyle(Contract):
    height: int = Field(ge=0)
    font_size: int = Field(gt=0)
    background: Text


class Theme(VersionedContract):
    colors: Colors
    background: Text
    font_family: Text
    narration: NarrationStyle
    transition_ms: int = Field(ge=0)


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_theme(default_path: Path, override_path: Path | None = None) -> Theme:
    """Load the default theme and apply a topic's partial overrides."""
    data = read_json(default_path)
    Theme.model_validate(data)
    if override_path is not None and override_path.is_file():
        override = read_json(override_path)
        if not isinstance(override, dict) or "schema_version" not in override:
            raise ContractError(f"{override_path} must be an object with schema_version")
        data = _merge(data, override)
    return Theme.model_validate(data)
