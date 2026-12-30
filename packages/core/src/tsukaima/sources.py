"""Interfaces through which a topic supplies data and visual assets."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol, Self, runtime_checkable

from pydantic import JsonValue, TypeAdapter, model_validator

from tsukaima.base import Contract, ContractError, Language, MarkerKind, MediaType, Slug, Text
from tsukaima.markers import EntityRef, asset_need
from tsukaima.plugins import EntryPoint, load_function, validate_result

if TYPE_CHECKING:
    from tsukaima.topic import Topic

logger = logging.getLogger(__name__)


class DateWindow(Contract):
    start: date
    end: date

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.start > self.end:
            raise ValueError("window start must not be after its end")
        return self


class WeeklySnapshot(Contract):
    window: DateWindow
    language: Language
    source: Text
    data: dict[str, JsonValue]


class VisualAsset(Contract):
    """One candidate asset. `label` tells candidates for the same entity apart."""

    asset_id: Slug
    entity: EntityRef
    path: Path
    media_type: MediaType
    label: str | None = None
    source_url: str | None = None
    credit: str | None = None
    license: str | None = None
    metadata: dict[str, JsonValue] = {}


@runtime_checkable
class DataSource(Protocol):
    """Weekly data. Selectors such as a region or category arrive through `SourceSpec.config`."""

    def get_weekly_snapshot(self, window: DateWindow) -> WeeklySnapshot: ...


@runtime_checkable
class VisualAssetSource(Protocol):
    def resolve(self, entity_ref: EntityRef) -> list[VisualAsset]:
        """Return candidates with the best first, or an empty list when nothing matches."""
        ...


class SourceSpec(Contract):
    """A factory inside the topic directory, called with `config` as keyword arguments."""

    entry: EntryPoint
    config: dict[str, JsonValue] = {}


class DataSourceSpec(SourceSpec):
    optional: bool = False


class AssetSourceSpec(SourceSpec):
    """`kinds` limits the entity kinds this source serves. Empty means every kind."""

    kinds: list[MarkerKind] = []

    def serves(self, kind: str) -> bool:
        return not self.kinds or kind in self.kinds


class TopicSources(Contract):
    data: dict[Slug, DataSourceSpec] = {}
    assets: dict[Slug, AssetSourceSpec] = {}


def load_source[T](topic_dir: Path, spec: SourceSpec, interface: type[T]) -> T:
    """Import and instantiate the source named by `spec`."""
    factory = load_function(topic_dir, spec.entry)
    try:
        instance: Any = factory(**spec.config)
    except TypeError as exc:
        raise ContractError(f"cannot load {spec.entry}: {exc}") from exc
    if not isinstance(instance, interface):
        raise ContractError(f"source {spec.entry} does not implement {interface.__name__}")
    return instance


_SNAPSHOT = TypeAdapter(WeeklySnapshot)
_ASSETS = TypeAdapter(list[VisualAsset])


def collect_snapshots(topic: Topic, window: DateWindow) -> dict[str, WeeklySnapshot]:
    """Return one snapshot per data source. Optional sources that fail are left out."""
    if not topic.sources.data:
        raise ContractError(f"{topic.id} declares no data source")
    snapshots = {}
    for name, spec in topic.sources.data.items():
        try:
            source = load_source(topic.directory, spec, DataSource)
            result = source.get_weekly_snapshot(window)
            snapshots[name] = validate_result(_SNAPSHOT, result, f"data source {name}")
        except Exception as exc:
            if not spec.optional:
                raise
            logger.warning("skipping optional data source %s of %s: %s", name, topic.id, exc)
    return snapshots


class ResolvedAssets(Contract):
    entity: EntityRef
    need: Literal["optional", "required"]
    candidates: list[VisualAsset]


def resolve_assets(topic: Topic, entities: Iterable[EntityRef]) -> list[ResolvedAssets]:
    """Look up asset candidates for every entity whose marker rule allows assets.

    Candidates from several sources are joined in the order the sources are declared.
    """
    loaded: dict[str, VisualAssetSource] = {}
    seen_entities: set[tuple[str, str]] = set()
    seen_assets: set[str] = set()
    resolved = []
    for item in entities:
        key = (item.kind, item.name)
        need = asset_need(topic.script_style.markers, item.kind)
        if need == "none" or key in seen_entities:
            continue
        seen_entities.add(key)
        entity = EntityRef(kind=item.kind, name=item.name)

        candidates = []
        for name, spec in topic.sources.assets.items():
            if not spec.serves(entity.kind):
                continue
            if name not in loaded:
                loaded[name] = load_source(topic.directory, spec, VisualAssetSource)
            found = validate_result(_ASSETS, loaded[name].resolve(entity), f"asset source {name}")
            for asset in found:
                if asset.asset_id in seen_assets:
                    raise ContractError(f"duplicate asset id: {asset.asset_id!r}")
                seen_assets.add(asset.asset_id)
            candidates += found

        if need == "required" and not candidates:
            raise ContractError(f"no asset found for [{entity.kind}: {entity.name}]")
        resolved.append(ResolvedAssets(entity=entity, need=need, candidates=candidates))
    return resolved
