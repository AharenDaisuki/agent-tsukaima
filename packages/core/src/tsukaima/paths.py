"""Locate the topics directory, the render package, and shared MCP servers."""

import os
from pathlib import Path

TOPICS_ENV = "TSUKAIMA_TOPICS_DIR"
RENDER_ENV = "TSUKAIMA_RENDER_DIR"
MCP_SERVERS_ENV = "TSUKAIMA_MCP_SERVERS_DIR"
ASSETS_ENV = "TSUKAIMA_ASSETS_DIR"


def _candidates() -> list[Path]:
    cwd = Path.cwd().resolve()
    return [cwd, *cwd.parents, *Path(__file__).resolve().parents]


def _from_env(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else None


def find_render_dir() -> Path | None:
    if explicit := _from_env(RENDER_ENV):
        return explicit
    for candidate in _candidates():
        render_dir = candidate / "packages" / "render"
        if (render_dir / "package.json").is_file():
            return render_dir
    return None


def find_topics_dir(explicit: Path | None = None) -> Path | None:
    if explicit is not None:
        return explicit.expanduser().resolve()
    if from_env := _from_env(TOPICS_ENV):
        return from_env
    render_dir = find_render_dir()
    if render_dir is not None and render_dir.parent.name == "packages":
        sibling = render_dir.parent.parent / "topics"
        if sibling.is_dir():
            return sibling
    for candidate in _candidates():
        if (candidate / "topics").is_dir():
            return candidate / "topics"
    return None


def find_mcp_servers_dir() -> Path | None:
    if explicit := _from_env(MCP_SERVERS_ENV):
        return explicit
    render_dir = find_render_dir()
    places = [render_dir.parent / "mcp-servers"] if render_dir is not None else []
    places += [candidate / "packages" / "mcp-servers" for candidate in _candidates()]
    return next((place for place in places if place.is_dir()), None)


def find_checkout() -> Path | None:
    """Return the Tsukaima checkout that holds the render package, if there is one."""
    render_dir = find_render_dir()
    if render_dir is not None and render_dir.parent.name == "packages":
        return render_dir.parent.parent
    return None


def find_assets_dir(explicit: Path | None = None) -> Path | None:
    """Return the directory that holds one asset directory per topic."""
    if explicit is not None:
        return explicit.expanduser().resolve()
    if from_env := _from_env(ASSETS_ENV):
        return from_env
    checkout = find_checkout()
    return checkout / "assets" if checkout is not None else None


def default_output_dir() -> Path:
    render_dir = find_render_dir()
    if render_dir is not None and render_dir.parent.name == "packages":
        return render_dir.parent.parent / "outputs"
    return Path.cwd() / "outputs"
