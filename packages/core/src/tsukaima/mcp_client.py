"""Start a declared MCP server over stdio and call its tools."""

from __future__ import annotations

import asyncio
import json
import os
import threading
from concurrent.futures import Future
from typing import Any

from mcp import Client, StdioServerParameters
from mcp.types import TextContent

from tsukaima.base import ContractError
from tsukaima.mcp_servers import McpServer
from tsukaima.paths import ASSETS_ENV

CONFIG_ENV = "TSUKAIMA_MCP_CONFIG"
_START_TIMEOUT_SEC = 30


def _child_env(server: McpServer) -> dict[str, str]:
    env = {CONFIG_ENV: json.dumps(server.config)}
    if assets := os.environ.get(ASSETS_ENV):
        env[ASSETS_ENV] = assets
    return env


def _payload(result: Any) -> Any:
    if result.structured_content is not None:
        data = result.structured_content
        if isinstance(data, dict) and set(data) == {"result"}:
            return data["result"]
        return data
    texts = [block.text for block in result.content if isinstance(block, TextContent)]
    if len(texts) == 1:
        try:
            return json.loads(texts[0])
        except json.JSONDecodeError:
            return texts[0]
    return texts


class McpClient:
    """A running stdio server. Use as a context manager."""

    def __init__(self, server: McpServer):
        self.server = server
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._queue: asyncio.Queue[Any] | None = None
        self._ready = threading.Event()
        self._start_error: BaseException | None = None

    def __enter__(self) -> McpClient:
        self._ready.clear()
        self._start_error = None
        self._thread = threading.Thread(target=self._run, name="mcp-client", daemon=True)
        self._thread.start()
        if not self._ready.wait(_START_TIMEOUT_SEC):
            self._shutdown()
            raise ContractError(f"cannot start MCP server {self.server.server!r}: timed out")
        if self._start_error is not None:
            self._shutdown()
            raise ContractError(
                f"cannot start MCP server {self.server.server!r}: {self._start_error}"
            ) from self._start_error
        return self

    def __exit__(self, *exc: object) -> None:
        self._shutdown()

    def list_tools(self) -> list[str]:
        result = self._submit("list_tools")
        return [tool.name for tool in result.tools]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        available = self.list_tools()
        if name not in available:
            known = ", ".join(available) or "none"
            raise ContractError(
                f"MCP server {self.server.server!r} has no tool {name!r}; available: {known}"
            )
        result = self._submit("call_tool", name, arguments or {})
        if result.is_error:
            raise ContractError(f"MCP tool {name!r} failed: {_payload(result)}")
        return _payload(result)

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._main())
        finally:
            loop.close()
            self._loop = None

    async def _main(self) -> None:
        self._queue = asyncio.Queue()
        params = StdioServerParameters(
            command=self.server.command,
            args=self.server.args,
            cwd=self.server.cwd,
            env=_child_env(self.server),
        )
        try:
            async with Client(params) as client:
                self._ready.set()
                while True:
                    item = await self._queue.get()
                    if item is None:
                        break
                    future, action, args = item
                    try:
                        if action == "list_tools":
                            future.set_result(await client.list_tools())
                        else:
                            future.set_result(await client.call_tool(args[0], args[1]))
                    except Exception as exc:
                        future.set_exception(exc)
        except Exception as exc:
            if not self._ready.is_set():
                self._start_error = exc
                self._ready.set()
            else:
                raise

    def _submit(self, action: str, *args: Any) -> Any:
        if self._loop is None or self._queue is None:
            raise ContractError(f"MCP server {self.server.server!r} is not running")
        future: Future[Any] = Future()

        def enqueue() -> None:
            assert self._queue is not None
            self._queue.put_nowait((future, action, args))

        self._loop.call_soon_threadsafe(enqueue)
        try:
            return future.result()
        except ContractError:
            raise
        except Exception as exc:
            raise ContractError(
                f"MCP server {self.server.server!r} failed to {action.replace('_', ' ')}: {exc}"
            ) from exc

    def _shutdown(self) -> None:
        loop, thread, queue = self._loop, self._thread, self._queue
        if loop is not None and queue is not None and thread is not None and thread.is_alive():
            loop.call_soon_threadsafe(queue.put_nowait, None)
            thread.join(timeout=_START_TIMEOUT_SEC)
        self._thread = None
        self._queue = None
