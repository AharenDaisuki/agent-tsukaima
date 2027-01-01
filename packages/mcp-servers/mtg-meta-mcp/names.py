"""Card-name helpers ported from mtg-meta-analyzer.

Source: https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/utils/card-normalizer.ts
License: MIT. This file is a Python rewrite of that TypeScript module.
"""

from __future__ import annotations

import re

DOUBLE_SLASH = re.compile(r"\s*//\s*")
SINGLE_SLASH = re.compile(r"(?<!/)\s*/\s*(?!/)")
LITERAL_SLASH_CARD_NAMES = frozenset({"Summon: Choco/Mog"})


def normalize_card_name(name: str) -> str:
    normalized = name.strip()
    normalized = re.sub(r"[\u2018\u2019\u201A]", "'", normalized)
    normalized = re.sub(r"[\u201C\u201D\u201E]", '"', normalized)
    normalized = DOUBLE_SLASH.sub(" // ", normalized)
    if normalized not in LITERAL_SLASH_CARD_NAMES:
        normalized = SINGLE_SLASH.sub(" // ", normalized)
    return normalized


def front_face(name: str) -> str:
    return normalize_card_name(name).split(" // ")[0]
