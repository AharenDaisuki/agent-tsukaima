"""Resolve CARD entities through the shared Scryfall MCP tools."""

from __future__ import annotations

from pathlib import Path

from tsukaima.base import ContractError
from tsukaima.markers import EntityRef
from tsukaima.mcp_client import McpClient
from tsukaima.mcp_servers import resolve_topic_mcp_servers
from tsukaima.sources import VisualAsset

KIND = "png"
LICENSE = "© Wizards of the Coast LLC"
TOPIC_DIR = Path(__file__).resolve().parents[1]


class ScryfallAssets:
    """`VisualAssetSource` that caches the default full-card image for each printing."""

    def __init__(
        self,
        topic_id: str = "mtg-weekly",
        kind: str = KIND,
        episode_id: str = "lookup",
        mcp: str = "scryfall",
    ):
        self.topic_id = topic_id
        self.kind = kind
        self.episode_id = episode_id
        self.mcp = mcp
        self._client = None

    def _scryfall(self):
        if self._client is None:
            servers = resolve_topic_mcp_servers(TOPIC_DIR)
            if self.mcp not in servers:
                raise ContractError(f"topic does not declare MCP server {self.mcp!r}")
            self._client = McpClient(servers[self.mcp])
            self._client.__enter__()
        return self._client

    def resolve(self, entity_ref: EntityRef) -> list[VisualAsset]:
        if entity_ref.kind != "CARD":
            return []
        found = []
        client = self._scryfall()
        for candidate in client.call_tool("resolve_card", {"name": entity_ref.name}):
            cached = client.call_tool(
                "cache_art", {"scryfall_id": candidate["scryfall_id"], "kind": self.kind}
            )
            found.append(
                VisualAsset(
                    asset_id=f"{candidate['scryfall_id']}-{self.kind}",
                    entity=entity_ref,
                    path=Path(cached["path"]),
                    media_type=cached["media_type"],
                    label=candidate.get("set"),
                    source_url=cached["source_url"],
                    credit=cached["credit"],
                    license=cached["license"] or LICENSE,
                    metadata=cached["metadata"],
                )
            )
        return found
