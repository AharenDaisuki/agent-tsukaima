"""The structured weekly summary produced by the analyst."""

from typing import Self

from pydantic import JsonValue, model_validator

from tsukaima.base import (
    ContractError,
    Language,
    Slug,
    Text,
    VersionedContract,
    Week,
    ensure_unique,
    json_schema_errors,
)
from tsukaima.episode import Segment
from tsukaima.markers import EntityRef, parse_markers
from tsukaima.topic import Topic


class Entity(EntityRef):
    id: Slug


class Analysis(VersionedContract):
    topic_id: Slug
    week: Week
    language: Language
    summary: Text
    entities: list[Entity] = []
    fields: dict[str, JsonValue]

    @model_validator(mode="after")
    def _unique_entities(self) -> Self:
        ensure_unique([e.id for e in self.entities], "entity id")
        ensure_unique([(e.kind, e.name) for e in self.entities], "entity name")
        return self

    def validate_for(self, topic: Topic) -> list[Segment]:
        """Check that this analysis fits `topic` and return the segments it activates."""
        if self.topic_id != topic.id:
            raise ContractError(f"analysis is for {self.topic_id!r}, expected {topic.id!r}")
        if self.language != topic.language:
            raise ContractError(
                f"analysis language is {self.language!r}, expected {topic.language!r}"
            )
        active = topic.episode.active_segments(self.fields)
        errors = json_schema_errors(
            topic.analysis_schema,
            self.fields,
            base_path=topic.directory / "analysis.schema.json",
            root=topic.directory,
        )
        if errors:
            raise ContractError(
                f"analysis fields do not match the topic schema: {'; '.join(errors)}"
            )
        return active

    def check_markers(self, script: str, topic: Topic) -> list[EntityRef]:
        """Check that every marker in `script` points at something in this analysis."""
        rules = topic.script_style.markers
        markers = parse_markers(script, rules)
        entities = {(e.kind, e.name) for e in self.entities}
        for marker in markers:
            if rules[marker.kind].target == "analysis_field":
                found = marker.name in self.fields
            else:
                found = (marker.kind, marker.name) in entities
            if not found:
                raise ContractError(f"unresolved marker [{marker.kind}: {marker.name}]")
        return markers
