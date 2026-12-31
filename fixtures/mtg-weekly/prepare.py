"""Download the sample card images and write the 40-second test tone."""

from __future__ import annotations

import json
import subprocess
import urllib.request
from pathlib import Path

from tsukaima.assets import FetchedAsset, open_store
from tsukaima.markers import EntityRef

ROOT = Path(__file__).resolve().parents[2]
TIMELINE = Path(__file__).resolve().parent / "episodes" / "sample" / "timeline.json"
USER_AGENT = "agent-tsukaima/0.1 (https://github.com/)"
CARDS = {
    "snakeskin-veil": ("Snakeskin Veil", "tdm", "159", "https://api.scryfall.com/cards/tdm/159"),
    "monastery-swiftspear": (
        "Monastery Swiftspear",
        "bro",
        "144",
        "https://api.scryfall.com/cards/bro/144",
    ),
}


def _get(url: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def download_cards() -> None:
    store = open_store("mtg-weekly")
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
    for asset_id, (name, set_code, number, api) in CARDS.items():
        card = json.loads(_get(api))
        image_url = card["image_uris"]["png"]
        request = urllib.request.Request(
            image_url, headers={"User-Agent": USER_AGENT, "Accept": "image/png"}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            content = response.read()
        stored = store.get_or_fetch(
            "scryfall",
            f"{set_code}/{number}:png",
            lambda content=content, name=name, card=card: FetchedAsset(
                content=content,
                extension=".png",
                media_type="image/png",
                entity=EntityRef(kind="CARD", name=name),
                source_url=card["scryfall_uri"].split("?")[0],
                credit=card["artist"],
                license="© Wizards of the Coast LLC",
                metadata={"image_kind": "png"},
            ),
            episode_id="sample",
            entity=EntityRef(kind="CARD", name=name),
        )
        expected = timeline["assets"][asset_id]["path"]
        if stored.relative_path != expected:
            raise SystemExit(f"{asset_id} landed at {stored.relative_path}, expected {expected}")
        print(stored.path)


def write_tone() -> None:
    from tsukaima.assets import topic_assets_dir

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
            "sine=frequency=440:duration=40",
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
