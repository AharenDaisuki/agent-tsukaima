"""The timeline, which describes everything shown in one episode."""

from typing import Literal, Self

from pydantic import Field, JsonValue, model_validator

from tsukaima.base import (
    Contract,
    MediaType,
    PositiveInt,
    RelativePath,
    Slug,
    Text,
    VersionedContract,
    ensure_unique,
)
from tsukaima.episode import DurationRange

MS_PER_SEC = 1000
DEFAULT_FPS = 30
DEFAULT_WIDTH_PX = 1920
DEFAULT_HEIGHT_PX = 1080


def frames_for(duration_ms: int, fps: int) -> int:
    """Return the number of frames needed to cover `duration_ms`, rounding up."""
    return -(-duration_ms * fps // MS_PER_SEC)


AssetScope = Literal["episode", "shared"]


class Asset(Contract):
    """A media file. `path` is relative to the directory chosen by `scope`."""

    path: RelativePath
    media_type: MediaType
    source_url: str | None = None
    credit: str | None = None
    license: str | None = None
    metadata: dict[str, JsonValue] = {}
    scope: AssetScope = "episode"


class Visual(Contract):
    kind: Slug
    role: Slug | None = None
    asset_id: Slug | None = None
    caption: str = ""
    credit: str | None = None
    data: dict[str, JsonValue] = {}

    def content_error(self, base_kind: str) -> str | None:
        """Check the content rules of a built-in visual kind."""
        if base_kind == "image" and self.asset_id is None:
            return f"an {self.kind} visual needs an asset_id"
        if base_kind == "chart" and not self.data:
            return f"a {self.kind} visual needs data"
        return None

    @model_validator(mode="after")
    def _has_content(self) -> Self:
        if error := self.content_error(self.kind):
            raise ValueError(error)
        return self


class Word(Contract):
    text: Text
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end_ms < self.start_ms:
            raise ValueError("word end_ms must not be before start_ms")
        return self


class Cue(Contract):
    """A timed action in a scene. `char_offset` is a position in `narration`."""

    action: Slug
    target: Slug
    char_offset: int = Field(ge=0)
    at_ms: int | None = Field(default=None, ge=0)


class Subtitle(Contract):
    """One on-screen caption. Times are relative to the scene start."""

    text: Text
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end_ms < self.start_ms:
            raise ValueError("subtitle end_ms must not be before start_ms")
        return self


class Scene(Contract):
    id: Slug
    segment: Slug | None = None
    narration: str = ""
    template: Slug
    visuals: list[Visual] = Field(min_length=1)
    bgm_mood: str | None = None
    transition: Slug = "fade"
    speaker: Slug | None = None
    delivery: Slug | None = None
    audio_path: RelativePath | None = None
    audio_offset_ms: int = Field(default=0, ge=0)
    duration_ms: PositiveInt | None = None
    words: list[Word] = []
    words_estimated: bool = False
    cues: list[Cue] = []
    subtitles: list[Subtitle] = []
    duration_frames: PositiveInt | None = None

    @model_validator(mode="after")
    def _unique_roles(self) -> Self:
        ensure_unique([v.role for v in self.visuals if v.role], "visual role")
        return self

    @model_validator(mode="after")
    def _cues_and_timing(self) -> Self:
        length = len(self.narration)
        previous = -1
        timed = [cue.at_ms for cue in self.cues if cue.at_ms is not None]
        if timed != sorted(timed):
            raise ValueError(f"scene {self.id} cues must be sorted by at_ms")
        for cue in self.cues:
            if cue.char_offset > length:
                raise ValueError(
                    f"scene {self.id} cue char_offset {cue.char_offset} is past the narration"
                )
            if cue.at_ms is not None:
                if cue.at_ms < previous:
                    raise ValueError(f"scene {self.id} cues must be sorted by at_ms")
                previous = cue.at_ms
                if self.duration_ms is not None and cue.at_ms > self.duration_ms:
                    raise ValueError(f"scene {self.id} cue at_ms {cue.at_ms} is past duration_ms")
        if self.duration_ms is not None and self.audio_offset_ms > self.duration_ms:
            raise ValueError(f"scene {self.id} audio_offset_ms is past duration_ms")
        return self


class Timeline(VersionedContract):
    topic_id: Slug
    episode_id: Slug
    fps: PositiveInt = DEFAULT_FPS
    width: PositiveInt = DEFAULT_WIDTH_PX
    height: PositiveInt = DEFAULT_HEIGHT_PX
    target_duration_sec: DurationRange
    assets: dict[Slug, Asset] = {}
    audio_path: RelativePath | None = None
    scenes: list[Scene] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        ensure_unique([s.id for s in self.scenes], "scene id")
        for scene in self.scenes:
            for visual in scene.visuals:
                if visual.asset_id is not None and visual.asset_id not in self.assets:
                    raise ValueError(f"scene {scene.id} uses unknown asset {visual.asset_id}")
            if scene.duration_ms is not None and scene.duration_frames is not None:
                expected = frames_for(scene.duration_ms, self.fps)
                if scene.duration_frames != expected:
                    raise ValueError(
                        f"scene {scene.id} has duration_frames={scene.duration_frames}, "
                        f"expected {expected}"
                    )
        return self

    def media_paths(self, scope: AssetScope = "episode") -> list[str]:
        paths = [asset.path for asset in self.assets.values() if asset.scope == scope]
        if scope == "shared":
            return list(dict.fromkeys(paths))
        if self.audio_path:
            paths.append(self.audio_path)
        paths += [s.audio_path for s in self.scenes if s.audio_path]
        return list(dict.fromkeys(paths))

    def total_frames(self) -> int:
        return sum(s.duration_frames or 0 for s in self.scenes)
