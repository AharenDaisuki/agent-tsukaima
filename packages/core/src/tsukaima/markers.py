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
    return locate_markers(text, rules)[0]


class MarkerHit(Contract):
    """A marker located in the spoken text produced by `locate_markers`."""

    kind: MarkerKind
    name: Text
    char_offset: int
    spoken: bool


def locate_markers(text: str, rules: Mapping[str, MarkerRule]) -> tuple[str, list[MarkerHit]]:
    """Return spoken text and each marker's offset in that text.

    Spoken markers keep their name. Unspoken markers are dropped and anchored to
    the following word, or to the end of the text when nothing follows.
    """
    parse_markers(text, rules)
    raw: list[str] = []
    pending: list[tuple[str, str, bool, int]] = []
    cursor = 0
    last = 0
    for match in _MARKER.finditer(text):
        chunk = text[last : match.start()]
        raw.append(chunk)
        cursor += len(chunk)
        kind, name = match.group(1), match.group(2).strip()
        spoken = rules[kind].spoken
        if spoken:
            pending.append((kind, name, True, cursor))
            raw.append(name)
            cursor += len(name)
        else:
            pending.append((kind, name, False, cursor))
        last = match.end()
    raw.append(text[last:])
    spoken_text, index_map = _collapse_ws("".join(raw))
    hits = []
    for kind, name, spoken, offset in pending:
        mapped = index_map[min(offset, len(index_map) - 1)]
        if not spoken:
            mapped = _next_word(spoken_text, mapped)
        hits.append(MarkerHit(kind=kind, name=name, char_offset=mapped, spoken=spoken))
    return spoken_text, hits


def _collapse_ws(text: str) -> tuple[str, list[int]]:
    """Collapse whitespace like `strip_markers` and map each original index."""
    out: list[str] = []
    index_map = [0] * (len(text) + 1)
    i = 0
    while i < len(text) and text[i].isspace():
        index_map[i] = 0
        i += 1
    started = False
    while i < len(text):
        if text[i].isspace():
            start = i
            while i < len(text) and text[i].isspace():
                i += 1
            if i >= len(text):
                for j in range(start, len(text) + 1):
                    index_map[j] = len(out)
                return "".join(out), index_map
            if started:
                out.append(" ")
            for j in range(start, i):
                index_map[j] = max(len(out) - 1, 0)
            continue
        started = True
        index_map[i] = len(out)
        out.append(text[i])
        i += 1
    index_map[len(text)] = len(out)
    return "".join(out), index_map


def _next_word(text: str, offset: int) -> int:
    while offset < len(text) and text[offset].isspace():
        offset += 1
    return offset
