"""Turn analysis fields into visual candidates with functions supplied by a topic."""

import copy
from dataclasses import dataclass
from typing import Any, Self

from pydantic import Field, JsonValue, TypeAdapter, model_validator

from tsukaima.analysis import Analysis, Entity
from tsukaima.base import Contract, ContractError, Slug, ensure_unique
from tsukaima.episode import Segment
from tsukaima.markers import EntityRef, asset_need
from tsukaima.plugins import call_function
from tsukaima.timeline import Visual
from tsukaima.topic import Topic


@dataclass(frozen=True)
class BindingContext:
    """Input of a binding function. `fields` holds only the fields its segment declares."""

    segment: Segment
    template: str
    week: str
    summary: str
    fields: dict[str, Any]
    entities: list[Entity]

    def entity(self, kind: str, name: str) -> Entity:
        for entity in self.entities:
            if entity.kind == kind and entity.name == name:
                return entity
        raise ContractError(f"analysis has no entity [{kind}: {name}]")


class DraftVisual(Contract):
    """A visual whose asset is still named by its entity."""

    kind: Slug
    role: Slug | None = None
    entity: EntityRef | None = None
    caption: str = ""
    credit: str | None = None
    data: dict[str, JsonValue] = {}

    def to_visual(self, asset_id: str | None = None) -> Visual:
        return Visual(**self.model_dump(exclude={"entity"}), asset_id=asset_id)


class VisualCandidate(Contract):
    """The visuals for one possible scene."""

    id: Slug
    visuals: list[DraftVisual] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_roles(self) -> Self:
        ensure_unique([v.role for v in self.visuals if v.role], "visual role")
        return self


class BoundCandidate(VisualCandidate):
    """A validated candidate together with the segment and template it was built for."""

    segment: Slug
    template: Slug


_CANDIDATES = TypeAdapter(list[VisualCandidate])


def _check_visual(
    visual: DraftVisual, topic: Topic, known: set[tuple[str, str]], label: str
) -> None:
    base = topic.base_kind(visual.kind)
    if base is None:
        raise ContractError(f"{label} uses unknown visual kind {visual.kind}")
    if base == "chart" and not visual.data:
        raise ContractError(f"{label}: a {visual.kind} visual needs data")
    if visual.entity is None:
        if base == "image":
            raise ContractError(f"{label}: an {visual.kind} visual needs an entity")
        return
    kind, name = visual.entity.kind, visual.entity.name
    if (kind, name) not in known:
        raise ContractError(f"{label} uses unknown entity [{kind}: {name}]")
    if asset_need(topic.script_style.markers, kind) == "none":
        raise ContractError(f"{label} uses [{kind}: {name}], but {kind} has no assets")


def build_candidates(topic: Topic, analysis: Analysis) -> list[BoundCandidate]:
    """Run the bindings of every active segment and validate what they produce."""
    segments = analysis.validate_for(topic)
    known = {(e.kind, e.name) for e in analysis.entities}
    built = []
    for segment in segments:
        for template_id, entry in segment.bindings.items():
            context = BindingContext(
                segment=segment.model_copy(deep=True),
                template=template_id,
                week=analysis.week,
                summary=analysis.summary,
                fields={f: copy.deepcopy(analysis.fields[f]) for f in segment.analysis_fields},
                entities=[e.model_copy() for e in analysis.entities],
            )
            candidates = call_function(topic.directory, entry, context, _CANDIDATES)
            where = f"{segment.id}/{template_id}"
            try:
                ensure_unique([c.id for c in candidates], f"candidate id in {where}")
            except ValueError as exc:
                raise ContractError(str(exc)) from exc

            template = topic.scene_templates.get(template_id)
            for candidate in candidates:
                label = f"candidate {where}/{candidate.id}"
                for visual in candidate.visuals:
                    _check_visual(visual, topic, known, label)
                template.match_visuals(candidate.visuals, label)
                built.append(
                    BoundCandidate(
                        segment=segment.id,
                        template=template_id,
                        id=candidate.id,
                        visuals=candidate.visuals,
                    )
                )
    return built
