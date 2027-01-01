"""Edge-TTS backend. Word timestamps require an explicit WordBoundary request."""

import edge_tts

from tsukaima.timeline import Word
from tsukaima.tts.base import SpeechRequest, SpeechResult, TTSCapabilities

# Edge reports offsets in 100-nanosecond units.
_TICKS_PER_MS = 10_000
_RATE_PERCENT_SCALE = 100


def _rate(value: float) -> str:
    percent = round((value - 1.0) * _RATE_PERCENT_SCALE)
    return f"{percent:+d}%"


class EdgeBackend:
    def capabilities(self, voice: str) -> TTSCapabilities:
        return TTSCapabilities(word_timestamps=True, instructions=False, cloning=False)

    def synthesize(self, request: SpeechRequest) -> SpeechResult:
        communicate = edge_tts.Communicate(
            request.text,
            request.voice,
            rate=_rate(request.rate),
            boundary="WordBoundary",
        )
        audio = bytearray()
        words: list[Word] = []
        for chunk in communicate.stream_sync():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = int(chunk["offset"]) // _TICKS_PER_MS
                end = start + int(chunk["duration"]) // _TICKS_PER_MS
                words.append(Word(text=str(chunk["text"]), start_ms=start, end_ms=max(end, start)))
        return SpeechResult(audio=bytes(audio), media_type="audio/mpeg", words=words or None)
