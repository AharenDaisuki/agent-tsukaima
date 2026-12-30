"""Entity markers embedded in narration scripts, such as `[SUBJECT: Example Name]`."""

import re
from collections.abc import Mapping
from typing import Literal, Self

from pydantic import model_validator

from tsukaima.base import Contract, ContractError, MarkerKind, Text

_MARKER = re.compile(r"\[([A-Z][A-Z0-9_]*):([^\[\]]*)\]")

AssetNeed = Literal["none", "optional", "required"]


class MarkerRule(Contract):
    """How one kind of marker is treated. `asset` says whether its entities have visuals."""

    spoken: bool = True
    target: Literal["entity", "analysis_field"] = "entity"
    asset: AssetNeed = "none"

    @model_validator(mode="after")
    def _asset_needs_entity(self) -> Self:
        if self.asset != "none" and self.target != "entity":
            raise ValueError("only markers that target an entity can have assets")
        return self


def asset_need(rules: Mapping[str, MarkerRule], kind: str) -> AssetNeed:
    rule = rules.get(kind)
    return rule.asset if rule else "none"


class EntityRef(Contract):
    """A reference to an entity, named exactly as in the data source."""

    kind: MarkerKind
    name: Text


def parse_markers(text: str, rules: Mapping[str, MarkerRule] | None = None) -> list[EntityRef]:
    """Return the markers in `text` in order of appearance."""
    markers = []
    for match in _MARKER.finditer(text):
        kind, name = match.group(1), match.group(2).strip()
        if not name:
            raise ContractError(f"empty marker: {match.group(0)}")
        if rules is not None and kind not in rules:
            raise ContractError(f"marker kind {kind} is not allowed: {match.group(0)}")
        markers.append(EntityRef(kind=kind, name=name))
    return markers


def strip_markers(text: str, rules: Mapping[str, MarkerRule]) -> str:
    """Return the spoken text. Unspoken markers are dropped and the rest keep their name."""
    parse_markers(text, rules)

    def spoken(match: re.Match[str]) -> str:
        return match.group(2).strip() if rules[match.group(1)].spoken else ""

    return re.sub(r"\s+", " ", _MARKER.sub(spoken, text)).strip()
