"""Structured outputs of the planning agents."""

from pydantic import Field, JsonValue

from tsukaima.analysis import Entity
from tsukaima.base import Contract, Slug, Text
from tsukaima.timeline import Cue


class AnalystDraft(Contract):
    summary: Text
    source: str | None = None
    entities: list[Entity] = []
    fields: dict[str, JsonValue]


class ScriptDraft(Contract):
    text: Text


class ScenePlan(Contract):
    id: Slug
    segment: Slug | None = None
    narration: str = ""
    template: Slug
    candidate_id: Slug | None = None
    delivery: Slug | None = None
    bgm_mood: str | None = None
    transition: Slug = "fade"
    caption: str = ""
    cues: list[Cue] = []


class DirectorDraft(Contract):
    scenes: list[ScenePlan] = Field(min_length=1)
