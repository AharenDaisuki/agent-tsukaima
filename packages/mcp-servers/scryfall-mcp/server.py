"""stdio MCP server for Scryfall card lookup and image caching."""

from __future__ import annotations

import json
import os
from typing import Any

from cards import Scryfall
from mcp.server import MCPServer

mcp = MCPServer("scryfall-mcp")
_CLIENT: Scryfall | None = None


def _client() -> Scryfall:
    global _CLIENT
    if _CLIENT is None:
        config = json.loads(os.environ.get("TSUKAIMA_MCP_CONFIG") or "{}")
        topic_id = config.get("topic_id")
        if not isinstance(topic_id, str) or not topic_id:
            raise ValueError("scryfall-mcp config needs topic_id")
        episode_id = config.get("episode_id")
        _CLIENT = Scryfall(
            topic_id,
            assets_dir=os.environ.get("TSUKAIMA_ASSETS_DIR"),
            episode_id=episode_id if isinstance(episode_id, str) and episode_id else "lookup",
        )
    return _CLIENT


@mcp.tool()
def resolve_card(name: str, all_prints: bool = False) -> list[dict]:
    """Find the default printing of a card. Set all_prints to list every printing."""
    return _client().resolve_card(name, all_prints=all_prints)


@mcp.tool()
def search_cards(
    name: str | None = None,
    set_code: str | None = None,
    collector_number: str | None = None,
    artist: str | None = None,
    art_tags: list[str] | None = None,
    kind: str | None = None,
    colors: list[str] | None = None,
    color_match: str = "at_least",
    color_identity: list[str] | None = None,
    color_identity_match: str = "at_least",
    types: list[str] | None = None,
    keywords: list[str] | None = None,
    oracle_text: str | None = None,
    function_tags: list[str] | None = None,
    mana_value: int | None = None,
    mana_value_match: str = "at_least",
    rarity: str | None = None,
    rarity_match: str = "exactly",
    format: str | None = None,
    layouts: list[str] | None = None,
    year: int | None = None,
    year_match: str = "exactly",
    language: str | None = None,
    border: str | None = None,
    frame: str | None = None,
    finishes: list[str] | None = None,
    unique: str = "prints",
    order: str | None = None,
    direction: str | None = None,
    page: int = 1,
    exclude: dict[str, Any] | None = None,
    any_of: list[dict[str, Any]] | None = None,
) -> dict:
    """Search cards with structured fields. Scryfall query syntax is compiled internally."""
    return _client().search_cards(
        name=name,
        set_code=set_code,
        collector_number=collector_number,
        artist=artist,
        art_tags=art_tags,
        kind=kind,
        colors=colors,
        color_match=color_match,
        color_identity=color_identity,
        color_identity_match=color_identity_match,
        types=types,
        keywords=keywords,
        oracle_text=oracle_text,
        function_tags=function_tags,
        mana_value=mana_value,
        mana_value_match=mana_value_match,
        rarity=rarity,
        rarity_match=rarity_match,
        format=format,
        layouts=layouts,
        year=year,
        year_match=year_match,
        language=language,
        border=border,
        frame=frame,
        finishes=finishes,
        unique=unique,
        order=order,
        direction=direction,
        page=page,
        exclude=exclude,
        any_of=any_of,
    )


@mcp.tool()
def get_card(scryfall_id: str) -> dict:
    """Return one card candidate by Scryfall id."""
    return _client().get_card(scryfall_id)


@mcp.tool()
def cache_art(scryfall_id: str, kind: str = "png") -> dict:
    """Download or reuse a cached card image and return its local path."""
    return _client().cache_art(scryfall_id, kind)


if __name__ == "__main__":
    mcp.run()
