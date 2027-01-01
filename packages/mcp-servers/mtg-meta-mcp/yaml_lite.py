"""Parse the analyzer archetype YAML subset without a third-party YAML package."""

from __future__ import annotations

from typing import Any

from tsukaima.base import ContractError


def parse_archetype_yaml(text: str) -> list[dict[str, Any]]:
    archetypes: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    current_card: dict[str, Any] | None = None
    in_archetypes = False
    in_signatures = False

    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        stripped = line.strip()
        if stripped == "archetypes:":
            in_archetypes = True
            continue
        if not in_archetypes:
            continue
        indent = len(line) - len(line.lstrip(" "))
        if stripped.startswith("- name:") and indent <= 2:
            if current is not None:
                if current_card is not None:
                    current.setdefault("signatureCards", []).append(current_card)
                    current_card = None
                archetypes.append(current)
            current = {"name": _scalar(stripped.split(":", 1)[1]), "signatureCards": []}
            in_signatures = False
            continue
        if current is None:
            continue
        if stripped == "signatureCards:":
            in_signatures = True
            continue
        if in_signatures and stripped.startswith("- name:"):
            if current_card is not None:
                current["signatureCards"].append(current_card)
            current_card = {"name": _scalar(stripped.split(":", 1)[1])}
            continue
        if current_card is not None and ":" in stripped:
            key, value = stripped.split(":", 1)
            key = key.strip()
            if key in {"minCopies", "exactCopies"}:
                current_card[key] = int(_scalar(value))
            elif key in {"usedInSideboard", "usedAsCommander"}:
                current_card[key] = _scalar(value).lower() == "true"
    if current is not None:
        if current_card is not None:
            current["signatureCards"].append(current_card)
        archetypes.append(current)
    if not archetypes:
        raise ContractError("archetype YAML contains no archetypes")
    return archetypes


def _scalar(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
        return text[1:-1]
    return text
