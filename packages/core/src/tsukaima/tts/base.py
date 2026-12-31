"""Contracts for replaceable speech backends and aligners."""

from pathlib import Path
from typing import Protocol, runtime_checkable

from pydantic import Field, JsonValue

from tsukaima.base import Contract, Language, MediaType
from tsukaima.timeline import Word


class TTSCapabilities(Contract):
    word_timestamps: bool
    instructions: bool
    cloning: bool
    max_chars: int | None = None


class SpeechRequest(Contract):
    text: str
    language: Language
    voice: str
    instruction: str | None = None
    rate: float = 1.0
    model: str | None = None
    options: dict[str, JsonValue] = {}


class SpeechResult(Contract):
    audio: bytes = Field(min_length=1)
    media_type: MediaType
    words: list[Word] | None = None


@runtime_checkable
class TTSBackend(Protocol):
    def capabilities(self, voice: str) -> TTSCapabilities: ...
    def synthesize(self, request: SpeechRequest) -> SpeechResult: ...


@runtime_checkable
class Aligner(Protocol):
    def align(self, audio: Path, text: str, language: str) -> list[Word]: ...
