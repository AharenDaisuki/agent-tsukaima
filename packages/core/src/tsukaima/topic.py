"""The topic contract and its loader."""

from pathlib import Path
from typing import Self

from pydantic import Field, JsonValue, TypeAdapter, model_validator

from tsukaima.base import (
    BUILTIN_VISUAL_KINDS,
    BuiltinVisualKind,
    Contract,
    ContractError,
    Language,
    MarkerKind,
    Slug,
    Text,
    VersionedContract,
    check_json_schema,
    read_json,
)
from tsukaima.episode import DurationRange, EpisodeSpec, SegmentFile
from tsukaima.markers import MarkerRule, asset_need
from tsukaima.mcp_servers import McpServerSpec
from tsukaima.plugins import EntryPoint
from tsukaima.sources import DataSource, TopicSources, VisualAssetSource, load_source
from tsukaima.templates import SceneTemplates, discover_templates
from tsukaima.theme import BUILTIN_TRANSITIONS
from tsukaima.tts.speech import SpeechConfig, default_speech


class ScriptStyle(Contract):
    tone: Text
    banned_words: list[Text] = []
    markers: dict[MarkerKind, MarkerRule] = {}


class AgentPrompt(Contract):
    system: str = ""
    examples: list[str] = []


class PromptPack(Contract):
    analyst: AgentPrompt = AgentPrompt()
    scriptwriter: AgentPrompt = AgentPrompt()
    director: AgentPrompt = AgentPrompt()


class _TopicFields(Contract):
    id: Slug
    name: Text
    language: Language
    script_style: ScriptStyle
    visual_kinds: dict[Slug, BuiltinVisualKind] = {}
    transitions: list[Slug] = []
    sources: TopicSources = TopicSources()
    mcp_servers: dict[Slug, McpServerSpec] = {}
    checks: dict[Slug, EntryPoint] = {}
    prompts: PromptPack = PromptPack()
    speech: SpeechConfig | None = None

    @model_validator(mode="after")
    def _no_builtin_clash(self) -> Self:
        for kind in self.visual_kinds:
            if kind in BUILTIN_VISUAL_KINDS:
                raise ValueError(f"visual kind {kind} is built in and cannot be redefined")
        return self

    @model_validator(mode="after")
    def _asset_kinds_declared(self) -> Self:
        for name, spec in self.sources.assets.items():
            for kind in spec.kinds:
                if asset_need(self.script_style.markers, kind) == "none":
                    raise ValueError(
                        f"asset source {name} serves {kind}, which is not a marker with assets"
                    )
        return self


class TopicConfig(_TopicFields, VersionedContract):
    """Contents of a topic's `topic.json`."""

    target_duration_sec: DurationRange


class Topic(_TopicFields):
    directory: Path = Field(exclude=True)
    episode: EpisodeSpec
    scene_templates: SceneTemplates
    analysis_schema: dict[str, JsonValue]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        check_json_schema(
            self.analysis_schema,
            "analysis schema",
            base_path=self.directory / "analysis.schema.json",
            root=self.directory,
        )
        properties = self.analysis_schema.get("properties")
        if not isinstance(properties, dict):
            raise ValueError("analysis schema must define `properties`")

        for template in self.scene_templates.templates:
            for slot in template.visuals:
                if self.base_kind(slot.kind) is None:
                    raise ValueError(f"template {template.id} uses unknown visual kind {slot.kind}")

        known = self.scene_templates.ids()
        for segment in self.episode.segments:
            for template in [*segment.templates, *segment.required_templates]:
                if template not in known:
                    raise ValueError(f"segment {segment.id} uses unknown template {template}")
            for field in segment.analysis_fields:
                if field not in properties:
                    raise ValueError(f"segment {segment.id} uses undefined field {field}")
        return self

    def base_kind(self, kind: str) -> str | None:
        """Return the built-in kind whose rules apply to `kind`, or None if undeclared."""
        return kind if kind in BUILTIN_VISUAL_KINDS else self.visual_kinds.get(kind)

    def has_transition(self, name: str) -> bool:
        return name in BUILTIN_TRANSITIONS or name in self.transitions

    def resolved_speech(self) -> SpeechConfig:
        return self.speech if self.speech is not None else default_speech(self.language)

    def data_sources(self) -> dict[str, DataSource]:
        return {
            name: load_source(self.directory, spec, DataSource)
            for name, spec in self.sources.data.items()
        }

    def asset_sources(self) -> dict[str, VisualAssetSource]:
        return {
            name: load_source(self.directory, spec, VisualAssetSource)
            for name, spec in self.sources.assets.items()
        }


def list_topics(topics_dir: Path) -> list[str]:
    if not topics_dir.is_dir():
        return []
    return sorted(p.parent.name for p in topics_dir.glob("*/topic.json"))


def load_topic(
    topics_dir: Path, topic_id: str, builtin_templates: SceneTemplates | None = None
) -> Topic:
    """Load one topic directory. `builtin_templates` come from the render package."""
    TypeAdapter(Slug).validate_python(topic_id)
    directory = topics_dir / topic_id
    if not (directory / "topic.json").is_file():
        raise ContractError(f"topic {topic_id!r} not found in {topics_dir}")

    config = TopicConfig.from_file(directory / "topic.json")
    segments = SegmentFile.from_file(directory / "segments.json")
    if config.id != topic_id or segments.topic_id != topic_id:
        raise ContractError(f"topic files in {directory} do not all declare {topic_id!r}")
    if config.transitions and not (directory / "templates" / "_transitions.ts").is_file():
        raise ContractError(
            f"{directory} declares transitions but has no templates/_transitions.ts"
        )

    templates = (builtin_templates or SceneTemplates()).merged(
        discover_templates(directory / "templates", schema_root=directory)
    )
    return Topic(
        **config.model_dump(exclude={"schema_version", "target_duration_sec"}),
        directory=directory.resolve(),
        episode=EpisodeSpec(
            target_duration_sec=config.target_duration_sec, segments=segments.segments
        ),
        scene_templates=templates,
        analysis_schema=read_json(directory / "analysis.schema.json"),
    )
