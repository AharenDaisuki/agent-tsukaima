"""Fallback alignment when a backend does not return word timestamps."""

from pathlib import Path

from tsukaima.timeline import Word
from tsukaima.tts.probe import probe_duration_ms


class LengthAligner:
    """Estimate word times from character length and the measured audio duration."""

    def align(self, audio: Path, text: str, language: str) -> list[Word]:
        duration = probe_duration_ms(audio)
        tokens = text.split()
        if not tokens:
            return []
        weights = [max(len(token), 1) for token in tokens]
        total = sum(weights)
        words: list[Word] = []
        cursor = 0
        consumed = 0
        for index, (token, weight) in enumerate(zip(tokens, weights, strict=True)):
            consumed += weight
            end = duration if index == len(tokens) - 1 else duration * consumed // total
            words.append(Word(text=token, start_ms=cursor, end_ms=max(end, cursor)))
            cursor = end
        return words
