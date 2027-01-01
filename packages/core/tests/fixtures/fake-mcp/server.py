"""Fake stdio MCP server used by the client contract tests."""

from __future__ import annotations

import json
import os

from mcp.server import MCPServer

mcp = MCPServer("Fake")


@mcp.tool()
def echo(text: str) -> dict:
    config = json.loads(os.environ.get("TSUKAIMA_MCP_CONFIG", "{}"))
    assets = os.environ.get("TSUKAIMA_ASSETS_DIR")
    return {"text": text, "config": config, "assets": assets}


if __name__ == "__main__":
    mcp.run()
