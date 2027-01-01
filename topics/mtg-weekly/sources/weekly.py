"""Load weekly online-event statistics through the mtg-meta MCP tools."""

from __future__ import annotations

from pathlib import Path

from tsukaima.base import ContractError
from tsukaima.mcp_client import McpClient
from tsukaima.mcp_servers import resolve_topic_mcp_servers
from tsukaima.sources import DateWindow, WeeklySnapshot

TOPIC_DIR = Path(__file__).resolve().parents[1]
TOOLS = (
    "get_weekly_metagame_share",
    "get_archetype_winrate_matrix",
    "get_top8_decks",
    "get_deck_iteration",
    "get_pickup_decklists",
    "get_breakout_cards",
)


class MtgWeeklyData:
    """`DataSource` that asks mtg-meta-mcp for the six weekly segment payloads."""

    def __init__(
        self,
        topic_id: str = "mtg-weekly",
        format: str = "Standard",
        days: int = 7,
        mcp: str = "mtg_meta",
    ):
        self.topic_id = topic_id
        self.format = format
        self.days = days
        self.mcp = mcp
        self._client = None

    def _mcp(self):
        if self._client is None:
            servers = resolve_topic_mcp_servers(TOPIC_DIR)
            if self.mcp not in servers:
                raise ContractError(f"topic does not declare MCP server {self.mcp!r}")
            self._client = McpClient(servers[self.mcp])
            self._client.__enter__()
        return self._client

    def get_weekly_snapshot(self, window: DateWindow) -> WeeklySnapshot:
        days = (window.end - window.start).days + 1
        arguments = {
            "format": self.format,
            "days": days,
            "end": window.end.isoformat(),
        }
        client = self._mcp()
        payload = {name: client.call_tool(name, arguments) for name in TOOLS}
        return WeeklySnapshot(
            window=window,
            language="en",
            source="mtg-meta-mcp",
            data={
                "format": self.format,
                "days": days,
                "online_only": True,
                "tools": payload,
            },
        )
