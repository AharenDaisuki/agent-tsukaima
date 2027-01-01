"""Offline TTS backend used by the core tests."""

import io
import math
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

from tsukaima.timeline import MS_PER_SEC, Word
from tsukaima.tts.base import SpeechRequest, SpeechResult, TTSCapabilities

MIN_DURATION_MS = 400
MS_PER_CHAR = 80
SAMPLE_RATE_HZ = 16000
SAMPLE_WIDTH_BYTES = 2
TONE_AMPLITUDE = 6000
TONE_HZ = 440


class FakeBackend:
    synthesize_calls = 0

    def __init__(
        self,
        with_words: bool = True,
        media_type: str = "audio/wav",
        max_chars: int | None = None,
    ):
        self.with_words = with_words
        self.media_type = media_type
        self.max_chars = max_chars
        self.calls = 0
        self.last_request: SpeechRequest | None = None

    def capabilities(self, voice: str) -> TTSCapabilities:
        return TTSCapabilities(
            word_timestamps=self.with_words,
            instructions=False,
            cloning=False,
            max_chars=self.max_chars,
        )

    def synthesize(self, request: SpeechRequest) -> SpeechResult:
        self.calls += 1
        type(self).synthesize_calls += 1
        self.last_request = request
        tokens = request.text.split() or ["."]
        duration_ms = max(MIN_DURATION_MS, MS_PER_CHAR * max(len(request.text), 1))
        audio = _audio(duration_ms, self.media_type)
        words = None
        if self.with_words:
            words = []
            step = duration_ms / len(tokens)
            for index, token in enumerate(tokens):
                start = int(index * step)
                end = duration_ms if index == len(tokens) - 1 else int((index + 1) * step)
                words.append(Word(text=token, start_ms=start, end_ms=max(end, start)))
        return SpeechResult(audio=audio, media_type=self.media_type, words=words)


def _audio(duration_ms: int, media_type: str) -> bytes:
    wav = _tone(duration_ms)
    if media_type == "audio/wav":
        return wav
    if media_type == "audio/mp4":
        return _to_m4a(wav)
    raise ValueError(f"unsupported fake media type: {media_type}")


def _tone(duration_ms: int) -> bytes:
    frames = max(1, int(SAMPLE_RATE_HZ * duration_ms / MS_PER_SEC))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(SAMPLE_WIDTH_BYTES)
        out.setframerate(SAMPLE_RATE_HZ)
        samples = (
            struct.pack(
                "<h",
                int(TONE_AMPLITUDE * math.sin(2 * math.pi * TONE_HZ * i / SAMPLE_RATE_HZ)),
            )
            for i in range(frames)
        )
        out.writeframes(b"".join(samples))
    return buffer.getvalue()


def _to_m4a(wav: bytes) -> bytes:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("ffmpeg is required to build fake m4a audio")
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "in.wav"
        target = Path(directory) / "out.m4a"
        source.write_bytes(wav)
        subprocess.run(
            [ffmpeg, "-y", "-i", str(source), "-c:a", "aac", str(target)],
            check=True,
            capture_output=True,
        )
        return target.read_bytes()
