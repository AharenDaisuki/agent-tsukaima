"""Declaration and lookup of the MCP servers a topic uses."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import JsonValue

from tsukaima.base import Contract, ContractError, Slug, Text, VersionedContract, read_json
from tsukaima.paths import MCP_SERVERS_ENV, find_mcp_servers_dir

if TYPE_CHECKING:
    from tsukaima.topic import Topic

MANIFEST = "server.json"


class McpServerSpec(Contract):
    """A server named in `topic.json`. `config` is handed to that server by the client."""

    server: Slug
    config: dict[str, JsonValue] = {}


class McpServerManifest(VersionedContract):
    """Contents of `<server>/server.json`."""

    command: Text
    args: list[str] = []


class McpServer(Contract):
    """Everything needed to start one server over stdio."""

    server: Slug
    command: Text
    args: list[str]
    cwd: Path
    config: dict[str, JsonValue]


def _locate(topic_dir: Path, server: str, shared: Path | None) -> Path:
    places = [topic_dir / "mcp" / server]
    if shared is not None:
        places.append(shared / server)
    for place in places:
        if (place / MANIFEST).is_file():
            return place.resolve()
    searched = ", ".join(str(p) for p in places)
    hint = "" if shared is not None else f"; set {MCP_SERVERS_ENV} for shared servers"
    raise ContractError(f"MCP server {server!r} not found in {searched}{hint}")


def resolve_mcp_servers(topic: Topic, servers_dir: Path | None = None) -> dict[str, McpServer]:
    """Find each declared server, preferring `<topic>/mcp/` over the shared directory."""
    return _resolve_specs(topic.directory, topic.mcp_servers, servers_dir)


def resolve_topic_mcp_servers(
    topic_dir: Path, servers_dir: Path | None = None
) -> dict[str, McpServer]:
    """Find servers declared in `<topic_dir>/topic.json` without loading the full topic."""
    payload = read_json(topic_dir / "topic.json")
    raw = payload.get("mcp_servers") or {}
    if not isinstance(raw, dict):
        raise ContractError(f"{topic_dir / 'topic.json'} has an invalid mcp_servers object")
    specs = {name: McpServerSpec.model_validate(spec) for name, spec in raw.items()}
    return _resolve_specs(topic_dir, specs, servers_dir)


def _resolve_specs(
    topic_dir: Path, specs: dict[str, McpServerSpec], servers_dir: Path | None
) -> dict[str, McpServer]:
    shared = servers_dir if servers_dir is not None else find_mcp_servers_dir()
    resolved = {}
    for name, spec in specs.items():
        cwd = _locate(topic_dir, spec.server, shared)
        manifest = McpServerManifest.from_file(cwd / MANIFEST)
        resolved[name] = McpServer(
            server=spec.server,
            command=manifest.command,
            args=manifest.args,
            cwd=cwd,
            config=spec.config,
        )
    return resolved
