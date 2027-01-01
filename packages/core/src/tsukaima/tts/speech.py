"""Topic speech configuration: speakers, voices, padding, and optional backends."""

from pydantic import Field, JsonValue

from tsukaima.base import Contract, RelativePath, Slug
from tsukaima.sources import SourceSpec

DEFAULT_EDGE_VOICES = {
    "en": "en-US-AndrewNeural",
    "zh": "zh-CN-XiaoxiaoNeural",
    "ja": "ja-JP-NanamiNeural",
    "ko": "ko-KR-SunHiNeural",
    "fr": "fr-FR-DeniseNeural",
    "de": "de-DE-KatjaNeural",
    "es": "es-ES-ElviraNeural",
}
DEFAULT_PADDING_BEFORE_MS = 250
DEFAULT_PADDING_AFTER_MS = 350


class PaddingMs(Contract):
    before: int = Field(default=DEFAULT_PADDING_BEFORE_MS, ge=0)
    after: int = Field(default=DEFAULT_PADDING_AFTER_MS, ge=0)


class SpeakerBackend(Contract):
    voice: str
    model: str | None = None
    voice_env: str | None = None
    rate: float = Field(default=1.0, gt=0)
    options: dict[str, JsonValue] = {}


class Speaker(Contract):
    backends: dict[Slug, SpeakerBackend] = {}
    styles: dict[Slug, str] = {}


class SpeechConfig(Contract):
    default_speaker: Slug = "host"
    lexicon: RelativePath | None = None
    padding_ms: PaddingMs = PaddingMs()
    speakers: dict[Slug, Speaker] = {}
    backends: dict[Slug, SourceSpec] = {}
    aligner: Slug | SourceSpec | None = None


def default_speech(language: str) -> SpeechConfig:
    """Return a speech config that uses a default Edge voice for `language`."""
    voice = DEFAULT_EDGE_VOICES.get(language.split("-", 1)[0], DEFAULT_EDGE_VOICES["en"])
    return SpeechConfig(speakers={"host": Speaker(backends={"edge": SpeakerBackend(voice=voice)})})
