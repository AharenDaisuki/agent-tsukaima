"""Cache downloaded tournament JSON and YAML outside the repository."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from constants import (
    HTTP_OK,
    JSON_EXTENSION,
    JSON_MEDIA_TYPE,
    YAML_EXTENSION,
    YAML_MEDIA_TYPE,
)
from fetch import Fetch

from tsukaima.assets import FetchedAsset, open_store
from tsukaima.base import ContractError


class SourceCache:
    """Fetch a URL, refresh the stored bytes, and fall back to the same key when offline."""

    def __init__(
        self,
        topic_id: str,
        namespace: str,
        fetch: Fetch,
        *,
        assets_dir: str | Path | None = None,
        episode_id: str = "weekly",
        offline: bool = False,
    ):
        self.topic_id = topic_id
        self.namespace = namespace
        self.fetch = fetch
        self.assets_dir = Path(assets_dir) if assets_dir is not None else None
        self.episode_id = episode_id
        self.offline = offline

    def get_bytes(self, key: str, url: str, accept: str, media_type: str, extension: str) -> bytes:
        store = open_store(self.topic_id, self.assets_dir)
        if not self.offline:
            try:
                status, body = self.fetch(url, accept)
            except (ContractError, OSError, TimeoutError):
                status, body = 0, b""
            if status == HTTP_OK and body:
                store.replace(
                    self.namespace,
                    key,
                    FetchedAsset(
                        content=body,
                        extension=extension,
                        media_type=media_type,
                        source_url=url,
                    ),
                )
                return body
        stored = store.get(self.namespace, key)
        if stored is None:
            raise ContractError(f"no cached {self.namespace} data for {key}")
        return stored.path.read_bytes()

    def get_json(self, key: str, url: str) -> Any:
        raw = self.get_bytes(key, url, JSON_MEDIA_TYPE, JSON_MEDIA_TYPE, JSON_EXTENSION)
        return json.loads(raw)

    def get_text(self, key: str, url: str) -> str:
        raw = self.get_bytes(key, url, YAML_MEDIA_TYPE, YAML_MEDIA_TYPE, YAML_EXTENSION)
        return raw.decode("utf-8")
