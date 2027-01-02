"""Look up Scryfall cards and cache their images."""

from __future__ import annotations

import http.client
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from http import HTTPStatus
from pathlib import Path
from typing import Any

from tsukaima.assets import FetchedAsset, StoredAsset, open_store
from tsukaima.base import ContractError
from tsukaima.markers import EntityRef

API = "https://api.scryfall.com"
USER_AGENT = "agent-tsukaima/0.1"
LICENSE = "© Wizards of the Coast LLC"
NAMESPACE = "scryfall"
ALLOWED_KINDS = ("png", "art", "art_crop")
KIND_MEDIA = {
    "png": ("image/png", ".png"),
    "art": ("image/webp", ".webp"),
    "art_crop": ("image/jpeg", ".jpg"),
}
SLOW_PATHS = ("/cards/named", "/cards/search")
FETCH_ATTEMPTS = 3
FETCH_TIMEOUT_SEC = 60
FETCH_RETRY_WAIT_SEC = 0.5
IMAGE_CHUNK_BYTES = 256 * 1024
SLOW_INTERVAL_SEC = 0.5  # /cards/named and /cards/search: 2 requests/second
API_INTERVAL_SEC = 0.1  # other Scryfall API endpoints: 10 requests/second
Fetch = Callable[[str, str], tuple[int, bytes]]
DEFAULT_PAGE = 1
_SERVER_DIR = Path(__file__).resolve().parent


def _search():
    if str(_SERVER_DIR) not in sys.path:
        sys.path.insert(0, str(_SERVER_DIR))
    import search

    return search


def default_fetch(url: str, accept: str) -> tuple[int, bytes]:
    if accept.startswith("image/"):
        return _fetch_image(url, accept)
    return _fetch(url, accept)


def _fetch(url: str, accept: str, extra: dict[str, str] | None = None) -> tuple[int, bytes]:
    headers = {"User-Agent": USER_AGENT, "Accept": accept, **(extra or {})}
    request = urllib.request.Request(url, headers=headers)
    last_error: Exception | None = None
    for _ in range(FETCH_ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_SEC) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
        except (TimeoutError, urllib.error.URLError, http.client.IncompleteRead) as exc:
            last_error = exc
            time.sleep(FETCH_RETRY_WAIT_SEC)
    raise ContractError(f"cannot fetch {url}: {last_error}")


def _fetch_image(url: str, accept: str, chunk: int = IMAGE_CHUNK_BYTES) -> tuple[int, bytes]:
    parts: list[bytes] = []
    start = 0
    while True:
        status, data = _fetch(url, accept, {"Range": f"bytes={start}-{start + chunk - 1}"})
        if status == HTTPStatus.OK and start == 0:
            return status, data
        if status == HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE:
            break
        if status not in {HTTPStatus.OK, HTTPStatus.PARTIAL_CONTENT} or not data:
            raise ContractError(f"cannot download image {url}")
        parts.append(data)
        start += len(data)
        if len(data) < chunk:
            break
    content = b"".join(parts)
    if not content:
        raise ContractError(f"cannot download image {url}")
    return HTTPStatus.OK, content


class Scryfall:
    """Rate-limited Scryfall access with an injectable HTTP fetch."""

    def __init__(
        self,
        topic_id: str,
        *,
        fetch: Fetch = default_fetch,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        assets_dir: str | Path | None = None,
        episode_id: str = "lookup",
    ):
        if not topic_id:
            raise ContractError("scryfall-mcp needs topic_id in its config")
        self.topic_id = topic_id
        self.fetch = fetch
        self.sleep = sleep
        self.clock = clock
        self.assets_dir = Path(assets_dir) if assets_dir is not None else None
        self.episode_id = episode_id
        self._last: dict[str, float] = {}
        self._cards: dict[str, dict[str, Any]] = {}

    def resolve_card(self, name: str, all_prints: bool = False) -> list[dict[str, Any]]:
        if not name.strip():
            raise ContractError("card name must not be empty")
        card = self._named("exact", name) or self._named("fuzzy", name)
        if card is None:
            return []
        if not all_prints:
            return [self._candidate(card)]
        prints = self._prints(card["name"])
        ordered = [card]
        seen = {card["id"]}
        for item in prints:
            if item["id"] not in seen:
                ordered.append(item)
                seen.add(item["id"])
        return [self._candidate(item) for item in ordered]

    def search_cards(
        self, filters: Mapping[str, Any] | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        params = _search().compile_search({**(filters or {}), **kwargs})
        query = {
            "q": params["q"],
            "unique": params["unique"],
            "page": params["page"],
        }
        if "order" in params:
            query["order"] = params["order"]
        if "dir" in params:
            query["dir"] = params["dir"]
        encoded = urllib.parse.urlencode(query)
        status, body = self._get(f"{API}/cards/search?{encoded}", "application/json")
        if status == HTTPStatus.NOT_FOUND:
            payload: dict[str, Any] = {"data": [], "total_cards": 0, "has_more": False}
        elif status != HTTPStatus.OK:
            raise ContractError(f"Scryfall search failed with HTTP {status}")
        else:
            payload = json.loads(body)
        cards = []
        for card in payload.get("data") or []:
            self._cards[card["id"]] = card
            candidate = self._candidate(card)
            if params.get("kind") and params["kind"] not in candidate["image_kinds"]:
                continue
            cards.append(candidate)
        return {
            "q": params["q"],
            "page": params.get("page", DEFAULT_PAGE),
            "total_cards": payload.get("total_cards") or 0,
            "has_more": bool(payload.get("has_more")),
            "cards": cards,
        }

    def get_card(self, scryfall_id: str) -> dict[str, Any]:
        if not scryfall_id.strip():
            raise ContractError("scryfall_id must not be empty")
        return self._candidate(self._card(scryfall_id))

    def cache_art(self, scryfall_id: str, kind: str = "png") -> dict[str, Any]:
        if kind not in ALLOWED_KINDS:
            allowed = ", ".join(ALLOWED_KINDS)
            raise ContractError(f"unsupported image kind {kind!r}; use one of {allowed}")
        store = open_store(self.topic_id, self.assets_dir)
        key = f"{scryfall_id}:{kind}"
        hit = store.get(NAMESPACE, key) is not None

        def download() -> FetchedAsset:
            card = self._card(scryfall_id)
            uris, face = self._image_uris(card)
            if kind not in uris:
                raise ContractError(f"card {scryfall_id} has no {kind} image")
            media_type, extension = KIND_MEDIA[kind]
            status, content = self._get(uris[kind], media_type, api=False)
            if status != HTTPStatus.OK or not content:
                raise ContractError(f"cannot download {kind} image for {scryfall_id}")
            return FetchedAsset(
                content=content,
                extension=extension,
                media_type=media_type,
                entity=EntityRef(kind="CARD", name=card["name"]),
                source_url=card["scryfall_uri"].split("?")[0],
                credit=self._artist(card, face),
                license=LICENSE,
                metadata=self._metadata(card, kind, face),
            )

        stored = store.get_or_fetch(
            NAMESPACE,
            key,
            download,
            episode_id=self.episode_id,
            entity=EntityRef(
                kind="CARD",
                name=self._cards.get(scryfall_id, {}).get("name", scryfall_id),
            ),
        )
        return self._cached(stored, hit=hit)

    def _named(self, mode: str, name: str) -> dict[str, Any] | None:
        query = urllib.parse.urlencode({mode: name})
        status, body = self._get(f"{API}/cards/named?{query}", "application/json")
        if status == HTTPStatus.NOT_FOUND:
            return None
        if status != HTTPStatus.OK:
            raise ContractError(f"Scryfall named lookup failed with HTTP {status}")
        card = json.loads(body)
        self._cards[card["id"]] = card
        return card

    def _prints(self, name: str) -> list[dict[str, Any]]:
        found = self.search_cards(name=name, unique="prints", page=DEFAULT_PAGE)
        cards = []
        for candidate in found["cards"]:
            card = self._cards.get(candidate["scryfall_id"])
            if card is not None:
                cards.append(card)
        return cards

    def _card(self, scryfall_id: str) -> dict[str, Any]:
        if scryfall_id in self._cards:
            return self._cards[scryfall_id]
        status, body = self._get(f"{API}/cards/{scryfall_id}", "application/json")
        if status == HTTPStatus.NOT_FOUND:
            raise ContractError(f"unknown Scryfall card {scryfall_id}")
        if status != HTTPStatus.OK:
            raise ContractError(f"Scryfall card lookup failed with HTTP {status}")
        card = json.loads(body)
        self._cards[card["id"]] = card
        return card

    def _get(self, url: str, accept: str, *, api: bool = True) -> tuple[int, bytes]:
        if api:
            self._wait(url)
        return self.fetch(url, accept)

    def _wait(self, url: str) -> None:
        path = urllib.parse.urlparse(url).path
        bucket = "slow" if path.startswith(SLOW_PATHS) else "api"
        delay = SLOW_INTERVAL_SEC if bucket == "slow" else API_INTERVAL_SEC
        now = self.clock()
        previous = self._last.get(bucket)
        if previous is not None:
            remaining = delay - (now - previous)
            if remaining > 0:
                self.sleep(remaining)
                now = self.clock()
        self._last[bucket] = now

    def _candidate(self, card: dict[str, Any]) -> dict[str, Any]:
        uris, face = self._image_uris(card)
        kinds = [kind for kind in ALLOWED_KINDS if kind in uris]
        candidate = {
            "scryfall_id": card["id"],
            "name": card["name"],
            "set": card.get("set"),
            "artist": self._artist(card, face),
            "source_url": card["scryfall_uri"].split("?")[0],
            "image_kinds": kinds,
        }
        if face:
            candidate["face"] = face
        return candidate

    def _image_uris(self, card: dict[str, Any]) -> tuple[dict[str, str], str | None]:
        if uris := card.get("image_uris"):
            return uris, None
        for face in card.get("card_faces") or []:
            if uris := face.get("image_uris"):
                return uris, face.get("name")
        return {}, None

    def _artist(self, card: dict[str, Any], face: str | None) -> str | None:
        if face:
            for item in card.get("card_faces") or []:
                if item.get("name") == face:
                    return item.get("artist") or card.get("artist")
        return card.get("artist")

    def _metadata(self, card: dict[str, Any], kind: str, face: str | None) -> dict[str, Any]:
        metadata: dict[str, Any] = {"image_kind": kind, "scryfall_id": card["id"]}
        if face:
            metadata["face"] = face
        return metadata

    def _cached(self, stored: StoredAsset, *, hit: bool) -> dict[str, Any]:
        record = stored.record
        return {
            "path": str(stored.path),
            "relative_path": stored.relative_path,
            "media_type": record.media_type,
            "source_url": record.source_url,
            "credit": record.credit,
            "license": record.license,
            "metadata": record.metadata,
            "cache_hit": hit,
        }
