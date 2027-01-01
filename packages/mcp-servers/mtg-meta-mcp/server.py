"""stdio MCP server for online MTG tournament statistics."""

from __future__ import annotations

import json
import os

from constants import DEFAULT_DAYS, DEFAULT_FORMAT
from mcp.server import MCPServer
from weekly import MetaStats

mcp = MCPServer("mtg-meta-mcp")
_CLIENT: MetaStats | None = None


def _client() -> MetaStats:
    global _CLIENT
    if _CLIENT is None:
        config = json.loads(os.environ.get("TSUKAIMA_MCP_CONFIG") or "{}")
        topic_id = config.get("topic_id")
        if not isinstance(topic_id, str) or not topic_id:
            raise ValueError("mtg-meta-mcp config needs topic_id")
        episode_id = config.get("episode_id")
        format_name = config.get("format")
        offline = os.environ.get("TSUKAIMA_MTG_META_OFFLINE") == "1"
        _CLIENT = MetaStats(
            topic_id,
            default_format=(
                format_name if isinstance(format_name, str) and format_name else DEFAULT_FORMAT
            ),
            assets_dir=os.environ.get("TSUKAIMA_ASSETS_DIR"),
            episode_id=episode_id if isinstance(episode_id, str) and episode_id else "weekly",
            offline=offline,
        )
    return _CLIENT


@mcp.tool()
def get_weekly_metagame_share(
    format: str | None = None,
    days: int = DEFAULT_DAYS,
    source: str | None = None,
    end: str | None = None,
) -> dict:
    """Return archetype shares, event counts, and week-over-week deltas."""
    return _client().get_weekly_metagame_share(format, days, source, end)


@mcp.tool()
def get_archetype_winrate_matrix(
    format: str | None = None,
    days: int = DEFAULT_DAYS,
    source: str | None = None,
    end: str | None = None,
) -> dict:
    """Return overall win rates and matchup records for each archetype."""
    return _client().get_archetype_winrate_matrix(format, days, source, end)


@mcp.tool()
def get_top8_decks(
    format: str | None = None,
    days: int = DEFAULT_DAYS,
    source: str | None = None,
    end: str | None = None,
) -> dict:
    """Return ranked Top 8 finishes from events that publish standings."""
    return _client().get_top8_decks(format, days, source, end)


@mcp.tool()
def get_deck_iteration(
    format: str | None = None,
    days: int = DEFAULT_DAYS,
    source: str | None = None,
    end: str | None = None,
) -> dict:
    """Return Winrate Splitter and Card Impact for the main archetypes."""
    return _client().get_deck_iteration(format, days, source, end)


@mcp.tool()
def get_pickup_decklists(
    format: str | None = None,
    days: int = DEFAULT_DAYS,
    source: str | None = None,
    end: str | None = None,
) -> dict:
    """Return low-share decks that still posted a high finish."""
    return _client().get_pickup_decklists(format, days, source, end)


@mcp.tool()
def get_breakout_cards(
    format: str | None = None,
    days: int = DEFAULT_DAYS,
    source: str | None = None,
    end: str | None = None,
) -> dict:
    """Return cards whose play rate rose versus the previous window."""
    return _client().get_breakout_cards(format, days, source, end)


if __name__ == "__main__":
    mcp.run()
