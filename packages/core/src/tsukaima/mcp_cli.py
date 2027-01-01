"""List and call MCP servers declared by a topic."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from tsukaima.base import ContractError
from tsukaima.mcp_client import McpClient
from tsukaima.mcp_servers import McpServer, resolve_topic_mcp_servers
from tsukaima.paths import ASSETS_ENV, find_topics_dir


def topic_directory(topic_id: str, topics_dir: Path | None = None) -> Path:
    """Return the directory of `topic_id` under the topics root."""
    root = find_topics_dir(topics_dir)
    if root is None:
        raise ContractError("cannot find the topics directory")
    directory = root / topic_id
    if not (directory / "topic.json").is_file():
        raise ContractError(f"topic {topic_id!r} not found in {root}")
    return directory


def apply_assets_dir(assets_dir: Path | None) -> None:
    """Expose `--assets-dir` to the MCP client through `TSUKAIMA_ASSETS_DIR`."""
    if assets_dir is not None:
        os.environ[ASSETS_ENV] = str(assets_dir.expanduser().resolve())


def declared_servers(topic_id: str, topics_dir: Path | None = None) -> dict[str, McpServer]:
    """Resolve every MCP server named by the topic."""
    return resolve_topic_mcp_servers(topic_directory(topic_id, topics_dir))


def list_declared(topic_id: str, topics_dir: Path | None = None) -> list[dict[str, Any]]:
    """Return the topic's MCP declarations without starting a server."""
    return [
        {"name": name, "server": server.server, "config": server.config}
        for name, server in declared_servers(topic_id, topics_dir).items()
    ]


def require_server(topic_id: str, server_name: str, topics_dir: Path | None = None) -> McpServer:
    """Return one declared server, or raise if the topic does not name it."""
    servers = declared_servers(topic_id, topics_dir)
    if server_name not in servers:
        known = ", ".join(servers) or "none"
        raise ContractError(
            f"topic {topic_id!r} does not declare MCP server {server_name!r}; available: {known}"
        )
    return servers[server_name]


def parse_tool_args(raw: str) -> dict[str, Any]:
    """Parse `--args` as a JSON object."""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContractError(f"invalid --args JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ContractError("--args must be a JSON object")
    return payload


def list_tools(
    topic_id: str,
    server_name: str,
    *,
    topics_dir: Path | None = None,
    assets_dir: Path | None = None,
) -> list[str]:
    """Start one declared server, list its tools, and stop it."""
    apply_assets_dir(assets_dir)
    server = require_server(topic_id, server_name, topics_dir)
    with McpClient(server) as client:
        return client.list_tools()


def call_tool(
    topic_id: str,
    server_name: str,
    tool: str,
    arguments: dict[str, Any] | None = None,
    *,
    topics_dir: Path | None = None,
    assets_dir: Path | None = None,
) -> Any:
    """Start one declared server, call `tool`, and stop it."""
    apply_assets_dir(assets_dir)
    server = require_server(topic_id, server_name, topics_dir)
    with McpClient(server) as client:
        return client.call_tool(tool, arguments or {})
