"""Signature-card archetype classification.

Source: https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/algorithms/archetype-classifier.ts
License: MIT. This file is a Python rewrite of the signature-card pass.
Centroid classification is left for a later phase.
"""

from __future__ import annotations

from typing import Any

from constants import OTHER_ARCHETYPE
from models import Decklist
from names import front_face


def classify_deck(deck: Decklist, archetypes: list[dict[str, Any]]) -> str:
    matched = classify_by_signature(deck, archetypes)
    return matched if matched is not None else OTHER_ARCHETYPE


def classify_by_signature(deck: Decklist, archetypes: list[dict[str, Any]]) -> str | None:
    mainboard = _counts(deck.mainboard)
    sideboard = _counts(deck.sideboard)
    best_name: str | None = None
    best_count = 0
    for archetype in archetypes:
        cards = archetype.get("signatureCards") or []
        if not cards:
            continue
        if all(_matches(card, mainboard, sideboard) for card in cards) and len(cards) > best_count:
            best_name = str(archetype["name"])
            best_count = len(cards)
    return best_name


def _matches(
    signature: dict[str, Any],
    mainboard: dict[str, int],
    sideboard: dict[str, int],
) -> bool:
    name = front_face(str(signature["name"]))
    zone = sideboard if signature.get("usedInSideboard") else mainboard
    quantity = zone.get(name, 0)
    if "exactCopies" in signature:
        return quantity == int(signature["exactCopies"])
    return quantity >= int(signature.get("minCopies", 1))


def _counts(cards: list) -> dict[str, int]:
    quantities: dict[str, int] = {}
    for card in cards:
        name = front_face(card.name)
        quantities[name] = quantities.get(name, 0) + card.quantity
    return quantities
