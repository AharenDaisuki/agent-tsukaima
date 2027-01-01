"""A record of how shared assets are used. It outlives the cached media files."""

import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tsukaima.base import Contract
from tsukaima.markers import EntityRef

Clock = Callable[[], datetime]
SQLITE_TIMEOUT_SEC = 30


def utc_now() -> datetime:
    return datetime.now(UTC)


def _stamp(moment: datetime) -> str:
    # One fixed format keeps text comparison in time order.
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


_SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    namespace TEXT NOT NULL,
    key TEXT NOT NULL,
    entity_kind TEXT,
    entity_name TEXT,
    media_type TEXT NOT NULL,
    source_url TEXT,
    credit TEXT,
    license TEXT,
    metadata TEXT NOT NULL,
    size INTEGER NOT NULL,
    seen_at TEXT NOT NULL,
    PRIMARY KEY (namespace, key)
);
CREATE TABLE IF NOT EXISTS uses (
    namespace TEXT NOT NULL,
    key TEXT NOT NULL,
    episode_id TEXT NOT NULL,
    entity_kind TEXT,
    entity_name TEXT,
    used_at TEXT NOT NULL,
    hit INTEGER NOT NULL,
    PRIMARY KEY (namespace, key, episode_id)
);
CREATE INDEX IF NOT EXISTS uses_time ON uses (used_at);
"""


class Usage(Contract):
    uses: int
    last_used: datetime


class AssetStats(Contract):
    namespace: str
    key: str
    entity_kind: str | None
    entity_name: str | None
    uses: int
    first_used: datetime
    last_used: datetime
    hit_rate: float
    cached: bool = False
    size: int
    media_type: str
    source_url: str | None
    credit: str | None
    license: str | None
    metadata: dict[str, Any]


class EntityStats(Contract):
    """`uses` counts the episodes in which any asset of the entity was used."""

    entity_kind: str | None
    entity_name: str | None
    uses: int
    assets: int
    first_used: datetime
    last_used: datetime
    hit_rate: float


def _window(since: datetime | None, until: datetime | None) -> tuple[str, list[str]]:
    clauses, params = ["1 = 1"], []
    if since is not None:
        clauses.append("u.used_at >= ?")
        params.append(_stamp(since))
    if until is not None:
        clauses.append("u.used_at < ?")
        params.append(_stamp(until))
    return " AND ".join(clauses), params


class UsageLog:
    def __init__(self, path: Path, clock: Clock = utc_now):
        self.path = path
        self.clock = clock

    @contextmanager
    def _db(self, write: bool = True) -> Iterator[sqlite3.Connection]:
        target: Path | str = self.path
        if write:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        elif not self.path.exists():
            target = ":memory:"  # Reading must not create the file.
        with closing(sqlite3.connect(target, timeout=SQLITE_TIMEOUT_SEC)) as db, db:
            db.row_factory = sqlite3.Row
            db.executescript(_SCHEMA)
            yield db

    def describe(
        self,
        namespace: str,
        key: str,
        *,
        media_type: str,
        size: int,
        entity: EntityRef | None = None,
        source_url: str | None = None,
        credit: str | None = None,
        license: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Store what is known about an asset. The first sighting time is kept."""
        with self._db() as db:
            db.execute(
                """
                INSERT INTO assets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (namespace, key) DO UPDATE SET
                    entity_kind = COALESCE(excluded.entity_kind, entity_kind),
                    entity_name = COALESCE(excluded.entity_name, entity_name),
                    media_type = excluded.media_type,
                    source_url = excluded.source_url,
                    credit = excluded.credit,
                    license = excluded.license,
                    metadata = excluded.metadata,
                    size = excluded.size
                """,
                (
                    namespace,
                    key,
                    entity.kind if entity else None,
                    entity.name if entity else None,
                    media_type,
                    source_url,
                    credit,
                    license,
                    json.dumps(metadata or {}, ensure_ascii=False),
                    size,
                    _stamp(self.clock()),
                ),
            )

    def record(
        self,
        namespace: str,
        key: str,
        episode_id: str,
        *,
        hit: bool,
        entity: EntityRef | None = None,
    ) -> None:
        """Count one use per episode. Repeats within the episode are ignored."""
        with self._db() as db:
            db.execute(
                "INSERT OR IGNORE INTO uses VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    namespace,
                    key,
                    episode_id,
                    entity.kind if entity else None,
                    entity.name if entity else None,
                    _stamp(self.clock()),
                    int(hit),
                ),
            )

    def usage(self) -> dict[tuple[str, str], Usage]:
        """Return lifetime usage. Unused assets report zero uses since first seen."""
        with self._db(write=False) as db:
            rows = db.execute(
                """
                SELECT a.namespace, a.key, COUNT(u.episode_id) AS uses,
                       COALESCE(MAX(u.used_at), a.seen_at) AS last_used
                FROM assets a LEFT JOIN uses u USING (namespace, key)
                GROUP BY a.namespace, a.key
                """
            ).fetchall()
        return {
            (r["namespace"], r["key"]): Usage(uses=r["uses"], last_used=r["last_used"])
            for r in rows
        }

    def by_asset(
        self, since: datetime | None = None, until: datetime | None = None
    ) -> list[AssetStats]:
        where, params = _window(since, until)
        with self._db(write=False) as db:
            rows = db.execute(
                f"""
                SELECT a.namespace, a.key, a.entity_kind, a.entity_name, a.media_type,
                       a.source_url, a.credit, a.license, a.metadata, a.size,
                       COUNT(*) AS uses, MIN(u.used_at) AS first_used,
                       MAX(u.used_at) AS last_used, AVG(u.hit) AS hit_rate
                FROM uses u JOIN assets a USING (namespace, key)
                WHERE {where}
                GROUP BY a.namespace, a.key
                ORDER BY uses DESC, last_used DESC, a.namespace, a.key
                """,
                params,
            ).fetchall()
        return [AssetStats(**{**dict(r), "metadata": json.loads(r["metadata"])}) for r in rows]

    def by_entity(
        self, since: datetime | None = None, until: datetime | None = None
    ) -> list[EntityStats]:
        where, params = _window(since, until)
        with self._db(write=False) as db:
            rows = db.execute(
                f"""
                SELECT u.entity_kind, u.entity_name,
                       COUNT(DISTINCT u.episode_id) AS uses,
                       COUNT(DISTINCT u.namespace || '/' || u.key) AS assets,
                       MIN(u.used_at) AS first_used, MAX(u.used_at) AS last_used,
                       AVG(u.hit) AS hit_rate
                FROM uses u
                WHERE {where}
                GROUP BY u.entity_kind, u.entity_name
                ORDER BY uses DESC, last_used DESC, u.entity_kind, u.entity_name
                """,
                params,
            ).fetchall()
        return [EntityStats(**dict(r)) for r in rows]
