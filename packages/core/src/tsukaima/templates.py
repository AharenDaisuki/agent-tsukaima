"""Discovery of scene templates laid out as `<dir>/<template-id>/template.json`."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol, Self

from pydantic import ConfigDict, Field, JsonValue, model_validator

from tsukaima.base import (
    Contract,
    ContractError,
    Slug,
    Text,
    VersionedContract,
    check_json_schema,
    ensure_unique,
    json_schema_errors,
)
from tsukaima.timeline import Asset, Scene

MANIFEST = "template.json"
COMPONENT = "index.tsx"


class SlotContent(Protocol):
    """What a template needs from a visual, whether or not its asset is chosen."""

    kind: str
    role: str | None
    data: dict[str, Any]


class VisualRule(Contract):
    """A requirement checked against `{"visual": ..., "asset": ...}` before rendering."""

    # `schema` is the JSON key; the attribute avoids shadowing `BaseModel.schema`.
    model_config = ConfigDict(extra="forbid", validate_by_name=True, serialize_by_alias=True)

    description: Text
    rule_schema: dict[str, JsonValue] = Field(alias="schema")

    @model_validator(mode="after")
    def _valid_schema(self) -> Self:
        check_json_schema(self.rule_schema, f"rule schema for {self.description!r}")
        return self


class VisualSlot(Contract):
    """One visual a template expects."""

    kind: Slug
    role: Slug | None = None
    optional: bool = False
    repeat: bool = False
    min_count: int = Field(default=1, ge=0)
    max_count: int | None = Field(default=None, ge=1)
    data_schema: dict[str, JsonValue] | None = None
    rules: list[VisualRule] = []

    @model_validator(mode="after")
    def _valid_schema(self) -> Self:
        if self.data_schema is not None:
            check_json_schema(self.data_schema, f"data_schema for {self.kind}")
        if self.repeat and self.optional:
            raise ValueError("a repeatable slot cannot also be optional")
        if not self.repeat and (self.min_count != 1 or self.max_count is not None):
            raise ValueError("min_count and max_count apply only to a repeatable slot")
        if self.max_count is not None and self.min_count > self.max_count:
            raise ValueError("min_count must not exceed max_count")
        return self


class TemplateManifest(VersionedContract):
    description: Text
    visuals: list[VisualSlot] = []
    actions: list[Slug] = []

    @model_validator(mode="after")
    def _unique_roles(self) -> Self:
        ensure_unique([v.role for v in self.visuals if v.role], "visual role")
        ensure_unique(self.actions, "cue action")
        return self


class SceneTemplate(Contract):
    id: Slug
    description: Text
    visuals: list[VisualSlot] = []
    actions: list[Slug] = []
    implemented: bool = False
    schema_path: Path | None = Field(default=None, exclude=True)
    schema_root: Path | None = Field(default=None, exclude=True)

    def check_cues(self, scene: Scene) -> None:
        """Reject cue actions this template does not declare."""
        allowed = set(self.actions)
        for cue in scene.cues:
            if cue.action not in allowed:
                raise ContractError(
                    f"scene {scene.id} uses cue action {cue.action!r}, "
                    f"which {self.id} does not support"
                )

    def check_scene(self, scene: Scene, assets: Mapping[str, Asset] | None = None) -> None:
        """Check that `scene` supplies the visuals and data this template expects."""
        for slot, visual in self.match_visuals(scene.visuals, f"scene {scene.id}"):
            if not slot.rules:
                continue
            asset = None
            if visual.asset_id is not None:
                if assets is None or visual.asset_id not in assets:
                    raise ContractError(
                        f"scene {scene.id} needs asset {visual.asset_id} to check {self.id} rules"
                    )
                asset = assets[visual.asset_id].model_dump(mode="json")
            subject = {"visual": visual.model_dump(mode="json"), "asset": asset}
            for rule in slot.rules:
                if errors := json_schema_errors(
                    rule.rule_schema,
                    subject,
                    base_path=self.schema_path,
                    root=self.schema_root,
                ):
                    raise ContractError(
                        f"scene {scene.id} breaks a rule of {self.id}: {rule.description} "
                        f"({'; '.join(errors)})"
                    )

    def match_visuals[V: SlotContent](
        self, visuals: Sequence[V], label: str
    ) -> list[tuple[VisualSlot, V]]:
        """Pair each slot with a visual and check that visual's data."""
        claimed = {slot.role for slot in self.visuals if slot.role}
        used: set[int] = set()
        matched: list[tuple[VisualSlot, V]] = []

        def matches(slot: VisualSlot, visual: V) -> bool:
            if visual.kind != slot.kind:
                return False
            return (visual.role == slot.role) if slot.role else (visual.role not in claimed)

        def take_one(slot: VisualSlot) -> V | None:
            for index, visual in enumerate(visuals):
                if index in used or not matches(slot, visual):
                    continue
                used.add(index)
                return visual
            return None

        def take_many(slot: VisualSlot) -> list[V]:
            found = []
            for index, visual in enumerate(visuals):
                if index in used or not matches(slot, visual):
                    continue
                used.add(index)
                found.append(visual)
            return found

        def check_data(slot: VisualSlot, visual: V) -> None:
            if slot.data_schema is None:
                return
            errors = json_schema_errors(
                slot.data_schema,
                visual.data,
                base_path=self.schema_path,
                root=self.schema_root,
            )
            if errors:
                raise ContractError(
                    f"{label} has invalid {slot.kind} data for {self.id}: " + "; ".join(errors)
                )

        # Role-specific slots choose first.
        for slot in sorted(self.visuals, key=lambda s: s.role is None):
            role = f" with role {slot.role}" if slot.role else ""
            if slot.repeat:
                found = take_many(slot)
                if len(found) < slot.min_count:
                    raise ContractError(
                        f"{label} needs at least {slot.min_count} {slot.kind} visual{role} "
                        f"for {self.id}"
                    )
                if slot.max_count is not None and len(found) > slot.max_count:
                    raise ContractError(
                        f"{label} has {len(found)} {slot.kind} visuals{role} for {self.id}; "
                        f"at most {slot.max_count} are allowed"
                    )
                for visual in found:
                    check_data(slot, visual)
                    matched.append((slot, visual))
                continue
            visual = take_one(slot)
            if visual is None:
                if slot.optional:
                    continue
                raise ContractError(f"{label} needs a {slot.kind} visual{role} for {self.id}")
            check_data(slot, visual)
            matched.append((slot, visual))
        return matched


class SceneTemplates(Contract):
    templates: list[SceneTemplate] = []

    @model_validator(mode="after")
    def _unique(self) -> Self:
        ensure_unique([t.id for t in self.templates], "template id")
        return self

    def ids(self) -> set[str]:
        return {t.id for t in self.templates}

    def implemented_ids(self) -> set[str]:
        return {t.id for t in self.templates if t.implemented}

    def get(self, template_id: str) -> SceneTemplate | None:
        return next((t for t in self.templates if t.id == template_id), None)

    def merged(self, other: "SceneTemplates") -> "SceneTemplates":
        """Return these templates with `other` added, overriding equal ids."""
        by_id = {t.id: t for t in [*self.templates, *other.templates]}
        return SceneTemplates(templates=list(by_id.values()))


def discover_templates(directory: Path, schema_root: Path | None = None) -> SceneTemplates:
    """Load every template under `directory`. Names starting with `_` are shared code."""
    if not directory.is_dir():
        return SceneTemplates()
    root = (schema_root or directory.parent).resolve()
    found = []
    for entry in sorted(directory.iterdir()):
        if not entry.is_dir() or entry.name.startswith(("_", ".")):
            continue
        manifest_path = entry / MANIFEST
        if not manifest_path.is_file():
            raise ContractError(f"template directory {entry} has no {MANIFEST}")
        manifest = TemplateManifest.from_file(manifest_path)
        for slot in manifest.visuals:
            if slot.data_schema is not None:
                check_json_schema(
                    slot.data_schema,
                    f"data_schema for {slot.kind} in {manifest_path}",
                    base_path=manifest_path,
                    root=root,
                )
            for rule in slot.rules:
                check_json_schema(
                    rule.rule_schema,
                    f"rule schema for {rule.description!r} in {manifest_path}",
                    base_path=manifest_path,
                    root=root,
                )
        found.append(
            SceneTemplate(
                id=entry.name,
                description=manifest.description,
                visuals=manifest.visuals,
                actions=manifest.actions,
                implemented=(entry / COMPONENT).is_file(),
                schema_path=manifest_path.resolve(),
                schema_root=root,
            )
        )
    return SceneTemplates(templates=found)
