"""Offline aligner used by the core tests."""

from pathlib import Path

from tsukaima.timeline import Word
from tsukaima.tts.align import LengthAligner


class FakeAligner:
    def align(self, audio: Path, text: str, language: str) -> list[Word]:
        words = LengthAligner().align(audio, text, language)
        return [
            word.model_copy(update={"start_ms": 7, "end_ms": max(word.end_ms, 7)}) for word in words
        ]
