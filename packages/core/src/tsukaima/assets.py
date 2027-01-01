"""Storage for media assets: a keyed store of shared assets and the layout around it."""

import hashlib
import os
import re
import shutil
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, JsonValue, StringConstraints, TypeAdapter, ValidationError

from tsukaima.base import (
    HASH_PREFIX_CHARS,
    SCHEMA_VERSION,
    Contract,
    ContractError,
    MediaType,
    Slug,
    Text,
    VersionedContract,
)
from tsukaima.markers import EntityRef
from tsukaima.paths import ASSETS_ENV, find_assets_dir, find_checkout
from tsukaima.timeline import Asset, AssetScope, Timeline
from tsukaima.usage import AssetStats, Clock, EntityStats, Usage, UsageLog, utc_now

MANIFEST = "asset.json"
ALIASES = "_aliases"
USAGE_FILE = "usage.sqlite3"
SLUG_MAX_CHARS = 48
DIR_MODE = 0o755
FILE_MODE = 0o644
DEFAULT_MAX_IDLE_DAYS = 90
DEFAULT_FREQUENT_USES = 5
DEFAULT_FREQUENT_IDLE_DAYS = 365
MAX_EXTENSION_CHARS = 8
_EXTENSION = rf"\.[a-z0-9]{{1,{MAX_EXTENSION_CHARS}}}"

_SLUG = TypeAdapter(Slug)
_FileName = Annotated[str, StringConstraints(pattern=rf"^media({_EXTENSION})?$")]


class _Description(Contract):
    media_type: MediaType
    entity: EntityRef | None = None
    source_url: str | None = None
    credit: str | None = None
    license: str | None = None
    metadata: dict[str, JsonValue] = {}


class FetchedAsset(_Description):
    """What a fetch function returns. `extension` includes the dot, such as `.png`."""

    content: bytes = Field(min_length=1)
    extension: Annotated[str, StringConstraints(pattern=rf"^({_EXTENSION})?$")] = ""


class AssetRecord(VersionedContract, _Description):
    """Contents of an asset's `asset.json`."""

    namespace: Slug
    key: Text
    file: _FileName
    size: int = Field(gt=0)
    sha256: str


class _Alias(VersionedContract):
    alias: Text
    namespace: Slug
    key: Text


def _entry_name(value: str) -> str:
    if not value:
        raise ContractError("asset keys and aliases must not be empty")
    slug = (
        re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:SLUG_MAX_CHARS].rstrip("-") or "asset"
    )
    return f"{slug}-{hashlib.sha256(value.encode()).hexdigest()[:HASH_PREFIX_CHARS]}"


@dataclass(frozen=True)
class StoredAsset:
    record: AssetRecord
    root: Path

    @property
    def relative_path(self) -> str:
        r = self.record
        return f"{r.namespace}/{_entry_name(r.key)}/{r.file}"

    @property
    def path(self) -> Path:
        return self.root / self.relative_path

    def to_asset(self) -> Asset:
        return Asset(
            **self.record.model_dump(
                include={"media_type", "source_url", "credit", "license", "metadata"}
            ),
            path=self.relative_path,
            scope="shared",
        )


class CachePolicy(Contract):
    """How long unused shared assets stay on disk."""

    max_idle_days: int = Field(default=DEFAULT_MAX_IDLE_DAYS, ge=0)
    frequent_uses: int = Field(default=DEFAULT_FREQUENT_USES, gt=0)
    frequent_idle_days: int = Field(default=DEFAULT_FREQUENT_IDLE_DAYS, ge=0)
    max_bytes: int | None = Field(default=None, ge=0)

    def idle_limit(self, uses: int) -> timedelta:
        days = self.frequent_idle_days if uses >= self.frequent_uses else self.max_idle_days
        return timedelta(days=days)


class PrunedAsset(Contract):
    namespace: str
    key: str
    size: int
    uses: int
    last_used: datetime
    reason: Literal["idle", "capacity"]


class AssetStore:
    """Shared assets addressed by a namespace and a key known before downloading.

    Pass `usage` to record how assets are used and to allow pruning.
    """

    def __init__(self, root: Path, usage: UsageLog | None = None):
        self.root = root
        self.usage = usage

    def _dir(self, namespace: str, key: str) -> Path:
        _SLUG.validate_python(namespace)
        return self.root / namespace / _entry_name(key)

    def _read(self, directory: Path) -> StoredAsset | None:
        try:
            record = AssetRecord.from_file(directory / MANIFEST)
            stored = StoredAsset(record, self.root)
            if stored.path.parent != directory or stored.path.stat().st_size != record.size:
                return None
        except (OSError, ValidationError):
            return None
        return stored

    def get(self, namespace: str, key: str) -> StoredAsset | None:
        """Return the stored asset without recording a use."""
        return self._read(self._dir(namespace, key))

    def entries(self) -> Iterator[StoredAsset]:
        if not self.root.is_dir():
            return
        for space in sorted(self.root.iterdir()):
            if space.name.startswith(("_", ".")) or not space.is_dir():
                continue
            for directory in sorted(space.iterdir()):
                if not directory.name.startswith(".") and (stored := self._read(directory)):
                    yield stored

    def put(self, namespace: str, key: str, fetched: FetchedAsset) -> StoredAsset:
        """Store an asset atomically. An intact asset that is already there wins."""
        target = self._dir(namespace, key)
        record = AssetRecord(
            **fetched.model_dump(exclude={"content", "extension"}),
            schema_version=SCHEMA_VERSION,
            namespace=namespace,
            key=key,
            file=f"media{fetched.extension}",
            size=len(fetched.content),
            sha256=hashlib.sha256(fetched.content).hexdigest(),
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".tmp-", dir=target.parent))
        try:
            (work / record.file).write_bytes(fetched.content)
            (work / MANIFEST).write_text(record.model_dump_json(indent=2) + "\n", "utf-8")
            work.chmod(DIR_MODE)
            if target.exists() and self._read(target) is None:
                self._discard(target)
            try:
                os.rename(work, target)
            except OSError:
                if (existing := self._read(target)) is None:
                    raise
                return existing
            return StoredAsset(record, self.root)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def replace(self, namespace: str, key: str, fetched: FetchedAsset) -> StoredAsset:
        """Store an asset atomically, overwriting an intact asset that is already there."""
        target = self._dir(namespace, key)
        record = AssetRecord(
            **fetched.model_dump(exclude={"content", "extension"}),
            schema_version=SCHEMA_VERSION,
            namespace=namespace,
            key=key,
            file=f"media{fetched.extension}",
            size=len(fetched.content),
            sha256=hashlib.sha256(fetched.content).hexdigest(),
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".tmp-", dir=target.parent))
        try:
            (work / record.file).write_bytes(fetched.content)
            (work / MANIFEST).write_text(record.model_dump_json(indent=2) + "\n", "utf-8")
            work.chmod(DIR_MODE)
            if target.exists():
                self._discard(target)
            os.rename(work, target)
            return StoredAsset(record, self.root)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    @staticmethod
    def _discard(directory: Path) -> None:
        trash = Path(tempfile.mkdtemp(prefix=".tmp-", dir=directory.parent))
        try:
            os.rename(directory, trash / "old")
        except FileNotFoundError:
            pass
        finally:
            shutil.rmtree(trash, ignore_errors=True)

    def _describe(self, stored: StoredAsset, entity: EntityRef | None = None) -> None:
        r = stored.record
        self.usage.describe(
            r.namespace,
            r.key,
            media_type=r.media_type,
            size=r.size,
            entity=entity or r.entity,
            source_url=r.source_url,
            credit=r.credit,
            license=r.license,
            metadata=r.metadata,
        )

    def _check_episode(self, episode_id: str | None) -> None:
        if self.usage is not None and not episode_id:
            raise ContractError("episode_id is required when asset usage is recorded")

    def _used(
        self, stored: StoredAsset, episode_id: str | None, hit: bool, entity: EntityRef | None
    ) -> StoredAsset:
        if self.usage is not None:
            r = stored.record
            self._describe(stored, entity)
            self.usage.record(r.namespace, r.key, episode_id, hit=hit, entity=entity or r.entity)
        return stored

    def get_or_fetch(
        self,
        namespace: str,
        key: str,
        fetch: Callable[[], FetchedAsset],
        *,
        episode_id: str | None = None,
        entity: EntityRef | None = None,
    ) -> StoredAsset:
        """Return the stored asset, calling `fetch` only when it is missing."""
        self._check_episode(episode_id)
        if stored := self.get(namespace, key):
            return self._used(stored, episode_id, True, entity)
        return self._used(self.put(namespace, key, fetch()), episode_id, False, entity)

    def _alias_path(self, alias: str) -> Path:
        return self.root / ALIASES / f"{_entry_name(alias)}.json"

    def link(self, alias: str, namespace: str, key: str) -> None:
        """Remember that `alias`, such as an entity name, leads to this asset."""
        path = self._alias_path(alias)
        entry = _Alias(schema_version=SCHEMA_VERSION, alias=alias, namespace=namespace, key=key)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(entry.model_dump_json(indent=2) + "\n")
        os.chmod(name, FILE_MODE)
        os.replace(name, path)

    def lookup(
        self, alias: str, *, episode_id: str | None = None, entity: EntityRef | None = None
    ) -> StoredAsset | None:
        """Return the asset linked to `alias`, or None if it is unknown or no longer stored."""
        self._check_episode(episode_id)
        try:
            entry = _Alias.from_file(self._alias_path(alias))
        except (OSError, ValidationError):
            return None
        stored = self.get(entry.namespace, entry.key)
        return self._used(stored, episode_id, True, entity) if stored else None

    def _log(self) -> UsageLog:
        if self.usage is None:
            raise ContractError(f"asset usage is not recorded for {self.root}")
        return self.usage

    def usage_stats(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
        by: Literal["asset", "entity"] = "asset",
    ) -> list[AssetStats] | list[EntityStats]:
        log = self._log()
        if by == "entity":
            return log.by_entity(since, until)
        return [
            s.model_copy(update={"cached": self.get(s.namespace, s.key) is not None})
            for s in log.by_asset(since, until)
        ]

    def prune(
        self, policy: CachePolicy | None = None, *, dry_run: bool = False
    ) -> list[PrunedAsset]:
        """Delete idle media, then the least used media while over capacity."""
        policy = policy or CachePolicy()
        log = self._log()
        now = log.clock()
        known = log.usage()

        kept, pruned = [], []
        for stored in self.entries():
            r = stored.record
            usage = known.get((r.namespace, r.key))
            if usage is None:
                usage = Usage(uses=0, last_used=now)
                if not dry_run:
                    self._describe(stored)
            item = PrunedAsset(
                namespace=r.namespace,
                key=r.key,
                size=r.size,
                uses=usage.uses,
                last_used=usage.last_used,
                reason="idle",
            )
            (pruned if now - usage.last_used > policy.idle_limit(usage.uses) else kept).append(item)

        if policy.max_bytes is not None:
            total = sum(item.size for item in kept)
            for item in sorted(kept, key=lambda i: (i.uses, i.last_used)):
                if total <= policy.max_bytes:
                    break
                total -= item.size
                pruned.append(item.model_copy(update={"reason": "capacity"}))

        if not dry_run:
            for item in pruned:
                self._discard(self._dir(item.namespace, item.key))
        return pruned


@dataclass(frozen=True)
class MediaDirs:
    """Where the media of one timeline is read from."""

    episode: Path
    shared: Path | None = None

    def root(self, scope: AssetScope) -> Path:
        if scope == "episode":
            return self.episode
        if self.shared is None:
            raise ContractError(f"no shared asset directory; pass --assets-dir or set {ASSETS_ENV}")
        return self.shared


def topic_assets_dir(topic_id: str, assets_dir: Path | None = None) -> Path | None:
    """Return `<assets>/<topic>`, following a symlink there. None if it does not exist."""
    root = find_assets_dir(assets_dir)
    if root is None:
        return None
    entry = root / _SLUG.validate_python(topic_id)
    if entry.is_dir():
        return entry.resolve()
    if entry.is_symlink():
        raise ContractError(f"{entry} is a broken symlink")
    return None


def media_dirs(timeline: Timeline, base_dir: Path, assets_dir: Path | None = None) -> MediaDirs:
    home = topic_assets_dir(timeline.topic_id, assets_dir)
    if home is None:
        return MediaDirs(episode=base_dir)
    dirs = MediaDirs(episode=home / "episodes" / timeline.episode_id, shared=home / "shared")
    for directory in (dirs.episode, dirs.shared):
        if directory.resolve() != directory:
            raise ContractError(f"{directory} must be a real directory inside {home}")
    return dirs


def open_store(topic_id: str, assets_dir: Path | None = None, clock: Clock = utc_now) -> AssetStore:
    """Open a topic's shared store with usage recording."""
    home = topic_assets_dir(topic_id, assets_dir)
    if home is None:
        raise ContractError(
            f"no asset directory for {topic_id}; link one into assets/ or set {ASSETS_ENV}"
        )
    checkout = find_checkout()
    if checkout is not None and home.is_relative_to(checkout.resolve()):
        raise ContractError(
            f"assets of {topic_id} are inside the repository; "
            "usage tracking and pruning need a directory outside it"
        )
    return AssetStore(home / "shared", UsageLog(home / USAGE_FILE, clock))
