import json
import shutil
import sys
from pathlib import Path

import pytest

from tsukaima.base import ContractError
from tsukaima.mcp_client import CONFIG_ENV, McpClient
from tsukaima.mcp_servers import McpServerSpec, resolve_mcp_servers, resolve_topic_mcp_servers

FAKE_MCP = Path(__file__).resolve().parent / "fixtures" / "fake-mcp"


def _install(topic, command: str, args: list[str]) -> None:
    directory = topic.directory / "mcp" / "feed-mcp"
    shutil.copytree(FAKE_MCP, directory)
    manifest = {"schema_version": 1, "command": command, "args": args}
    (directory / "server.json").write_text(json.dumps(manifest), encoding="utf-8")
    topic.mcp_servers["feed"] = McpServerSpec(server="feed-mcp", config={"region": "north"})


def test_client_starts_and_calls_a_tool(topic, assets_dir):
    _install(topic, sys.executable, ["server.py"])
    server = resolve_mcp_servers(topic)["feed"]
    with McpClient(server) as client:
        assert "echo" in client.list_tools()
        result = client.call_tool("echo", {"text": "hello"})
    assert result == {
        "text": "hello",
        "config": {"region": "north"},
        "assets": str(assets_dir),
    }


def test_client_reports_unknown_tool(topic):
    _install(topic, sys.executable, ["server.py"])
    server = resolve_mcp_servers(topic)["feed"]
    with McpClient(server) as client:
        with pytest.raises(ContractError, match="no tool 'missing'"):
            client.call_tool("missing")


def test_client_reports_start_failure(topic):
    _install(topic, "tsukaima-missing-mcp-server", [])
    server = resolve_mcp_servers(topic)["feed"]
    with pytest.raises(ContractError, match="cannot start MCP server"):
        with McpClient(server):
            pass


def test_missing_server_is_reported(topic):
    topic.mcp_servers["feed"] = McpServerSpec(server="feed-mcp")
    with pytest.raises(ContractError, match="not found"):
        resolve_mcp_servers(topic)


def test_config_env_name_is_stable():
    assert CONFIG_ENV == "TSUKAIMA_MCP_CONFIG"


def test_resolve_topic_mcp_servers_reads_topic_json(topic):
    _install(topic, sys.executable, ["server.py"])
    topic_json = topic.directory / "topic.json"
    payload = json.loads(topic_json.read_text(encoding="utf-8"))
    payload["mcp_servers"] = {"feed": {"server": "feed-mcp", "config": {"region": "north"}}}
    topic_json.write_text(json.dumps(payload), encoding="utf-8")
    server = resolve_topic_mcp_servers(topic.directory)["feed"]
    assert server.command == sys.executable
    assert server.config == {"region": "north"}
