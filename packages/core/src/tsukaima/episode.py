"""Episode length and the fixed video segments of a topic."""

from collections.abc import Iterable, Mapping
from typing import Any, Self

from pydantic import Field, model_validator

from tsukaima.base import (
    Contract,
    ContractError,
    PositiveInt,
    Slug,
    Text,
    VersionedContract,
    ensure_unique,
)
from tsukaima.plugins import EntryPoint


class DurationRange(Contract):
    min: float = Field(gt=0)
    max: float = Field(gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.min > self.max:
            raise ValueError("min duration must not exceed max duration")
        return self

    def contains(self, seconds: float) -> bool:
        return self.min <= seconds <= self.max


class Segment(Contract):
    id: Slug
    name: Text
    required: bool
    order: PositiveInt
    summary: Text
    analysis_fields: list[Slug] = Field(min_length=1)
    templates: list[Slug] = Field(min_length=1)
    required_templates: list[Slug] = []
    bindings: dict[Slug, EntryPoint] = {}

    @model_validator(mode="after")
    def _bound_templates_listed(self) -> Self:
        for template in self.bindings:
            if template not in self.templates:
                raise ValueError(
                    f"segment {self.id} binds template {template}, which it does not list"
                )
        ensure_unique(self.required_templates, f"required template in {self.id}")
        for template in self.required_templates:
            if template not in self.templates:
                raise ValueError(
                    f"segment {self.id} requires template {template}, which it does not list"
                )
        return self


class SegmentFile(VersionedContract):
    """Contents of a topic's `segments.json`."""

    topic_id: Slug
    segments: list[Segment] = Field(min_length=1)


class EpisodeSpec(Contract):
    target_duration_sec: DurationRange
    segments: list[Segment] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_and_sorted(self) -> Self:
        ensure_unique([s.id for s in self.segments], "segment id")
        ensure_unique([s.order for s in self.segments], "segment order")
        self.segments = sorted(self.segments, key=lambda s: s.order)
        return self

    @property
    def required_segments(self) -> list[Segment]:
        return [s for s in self.segments if s.required]

    @property
    def optional_segments(self) -> list[Segment]:
        return [s for s in self.segments if not s.required]

    def accepts_duration(self, seconds: float) -> bool:
        return self.target_duration_sec.contains(seconds)

    def active_segments(self, fields: Mapping[str, Any]) -> list[Segment]:
        """Return the segments for one episode: all required ones and the optional ones present.

        An optional segment is present when it supplies a field that no required segment uses.
        """
        shared = {f for s in self.required_segments for f in s.analysis_fields}
        active, missing = [], []
        for segment in self.segments:
            absent = [f for f in segment.analysis_fields if f not in fields]
            if not segment.required:
                own = [f for f in segment.analysis_fields if f not in shared]
                if not any(f in fields for f in (own or segment.analysis_fields)):
                    continue
            missing += [f for f in absent if f not in missing]
            active.append(segment)
        if missing:
            raise ContractError(f"analysis is missing required fields: {', '.join(missing)}")
        return active

    def missing_segments(
        self, covered: Iterable[str | None], fields: Mapping[str, Any] | None = None
    ) -> list[str]:
        """Return expected segment ids absent from `covered`, in default order.

        With `fields`, optional segments active in that analysis are expected too.
        """
        expected = self.required_segments if fields is None else self.active_segments(fields)
        present = set(covered)
        return [s.id for s in expected if s.id not in present]

    def unexpected_segments(
        self, covered: Iterable[str | None], fields: Mapping[str, Any]
    ) -> list[str]:
        """Return optional segment ids that have scenes but no data in `fields`."""
        active = {s.id for s in self.active_segments(fields)}
        present = set(covered)
        return [s.id for s in self.optional_segments if s.id in present and s.id not in active]
