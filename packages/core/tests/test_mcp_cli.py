import json
import shutil
import sys
from pathlib import Path

from typer.testing import CliRunner

from tsukaima.cli import app

FAKE_MCP = Path(__file__).resolve().parent / "fixtures" / "fake-mcp"
runner = CliRunner()


def _install(topic_dir: Path) -> None:
    directory = topic_dir / "mcp" / "feed-mcp"
    shutil.copytree(FAKE_MCP, directory)
    manifest = {"schema_version": 1, "command": sys.executable, "args": ["server.py"]}
    (directory / "server.json").write_text(json.dumps(manifest), encoding="utf-8")
    topic_json = topic_dir / "topic.json"
    payload = json.loads(topic_json.read_text(encoding="utf-8"))
    payload["mcp_servers"] = {"feed": {"server": "feed-mcp", "config": {"region": "north"}}}
    topic_json.write_text(json.dumps(payload), encoding="utf-8")


def _invoke(topics_dir: Path, args: list[str]):
    return runner.invoke(app, [*args, "--topics-dir", str(topics_dir)])


def test_mcp_list_reads_declarations(topic, topics_dir):
    _install(topic.directory)
    result = _invoke(topics_dir, ["mcp", "list", "--topic", "test-topic"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == [
        {"name": "feed", "server": "feed-mcp", "config": {"region": "north"}}
    ]


def test_mcp_tools_and_call_use_declared_server(topic, topics_dir, assets_dir):
    _install(topic.directory)
    tools = _invoke(
        topics_dir,
        ["mcp", "tools", "--topic", "test-topic", "--server", "feed"],
    )
    assert tools.exit_code == 0
    assert "echo" in json.loads(tools.stdout)

    called = runner.invoke(
        app,
        [
            "mcp",
            "call",
            "--topic",
            "test-topic",
            "--server",
            "feed",
            "--tool",
            "echo",
            "--args",
            '{"text":"hello"}',
            "--topics-dir",
            str(topics_dir),
            "--assets-dir",
            str(assets_dir),
        ],
    )
    assert called.exit_code == 0
    assert json.loads(called.stdout) == {
        "text": "hello",
        "config": {"region": "north"},
        "assets": str(assets_dir),
    }


def test_mcp_call_rejects_unknown_server(topic, topics_dir):
    _install(topic.directory)
    result = _invoke(
        topics_dir,
        ["mcp", "call", "--topic", "test-topic", "--server", "missing", "--tool", "echo"],
    )
    assert result.exit_code == 1
    assert "error:" in result.stderr
    assert "missing" in result.stderr


def test_mcp_call_rejects_invalid_args(topic, topics_dir):
    _install(topic.directory)
    result = _invoke(
        topics_dir,
        [
            "mcp",
            "call",
            "--topic",
            "test-topic",
            "--server",
            "feed",
            "--tool",
            "echo",
            "--args",
            "[]",
        ],
    )
    assert result.exit_code == 1
    assert "error:" in result.stderr
    assert "JSON object" in result.stderr
