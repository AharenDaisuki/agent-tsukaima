"""Download the sample card images and write the 40-second test tone."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tsukaima.assets import topic_assets_dir
from tsukaima.mcp_client import McpClient
from tsukaima.mcp_servers import resolve_topic_mcp_servers

ROOT = Path(__file__).resolve().parents[2]
TOPIC_DIR = ROOT / "topics" / "mtg-weekly"
TIMELINE = Path(__file__).resolve().parent / "episodes" / "sample" / "timeline.json"
CARDS = ("Snakeskin Veil", "Monastery Swiftspear")
ASSET_IDS = {
    "Snakeskin Veil": "snakeskin-veil",
    "Monastery Swiftspear": "monastery-swiftspear",
}
TONE_HZ = 440
TONE_DURATION_SEC = 40


def download_cards() -> None:
    servers = resolve_topic_mcp_servers(TOPIC_DIR)
    if "scryfall" not in servers:
        raise SystemExit("mtg-weekly does not declare the scryfall MCP server")
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
    with McpClient(servers["scryfall"]) as client:
        for name in CARDS:
            candidates = client.call_tool("resolve_card", {"name": name})
            if not candidates:
                raise SystemExit(f"Scryfall has no card named {name}")
            cached = client.call_tool(
                "cache_art", {"scryfall_id": candidates[0]["scryfall_id"], "kind": "png"}
            )
            asset_id = ASSET_IDS[name]
            expected = timeline["assets"][asset_id]["path"]
            if cached["relative_path"] != expected:
                raise SystemExit(
                    f"{asset_id} landed at {cached['relative_path']}, expected {expected}"
                )
            print(cached["path"])
            again = client.call_tool(
                "cache_art", {"scryfall_id": candidates[0]["scryfall_id"], "kind": "png"}
            )
            if not again["cache_hit"]:
                raise SystemExit(f"{asset_id} was downloaded again instead of hitting the cache")


def write_tone() -> None:
    home = topic_assets_dir("mtg-weekly")
    if home is None:
        raise SystemExit("link assets/mtg-weekly to a directory outside the repository first")
    target = home / "episodes" / "sample" / "test-tone.m4a"
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={TONE_HZ}:duration={TONE_DURATION_SEC}",
            "-c:a",
            "aac",
            str(target),
        ],
        check=True,
    )
    print(target)


if __name__ == "__main__":
    download_cards()
    write_tone()
