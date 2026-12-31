"""Cache synthesized audio and the backend's original word timestamps."""

import hashlib
import json
from pathlib import Path

from tsukaima.base import ContractError
from tsukaima.timeline import Word
from tsukaima.tts.base import SpeechRequest, SpeechResult

CACHE_DIR = "speech"


def cache_key(backend: str, request: SpeechRequest, extra: dict | None = None) -> str:
    payload = {
        "backend": backend,
        "text": request.text,
        "language": request.language,
        "voice": request.voice,
        "instruction": request.instruction,
        "rate": request.rate,
        "model": request.model,
        "options": request.options,
        "extra": extra or {},
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def cache_paths(episode_dir: Path, key: str, extension: str) -> tuple[Path, Path]:
    directory = episode_dir / CACHE_DIR
    return directory / f"{key}{extension}", directory / f"{key}.json"


def read_cache(episode_dir: Path, key: str, extension: str) -> SpeechResult | None:
    audio_path, meta_path = cache_paths(episode_dir, key, extension)
    if not audio_path.is_file() or not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        words = meta.get("words")
        return SpeechResult(
            audio=audio_path.read_bytes(),
            media_type=meta["media_type"],
            words=None if words is None else [Word.model_validate(w) for w in words],
        )
    except (OSError, ValueError, KeyError):
        return None


def read_cached(episode_dir: Path, key: str) -> SpeechResult | None:
    """Return a cached result, using the stored media type to find the audio file."""
    meta_path = episode_dir / CACHE_DIR / f"{key}.json"
    if not meta_path.is_file():
        return None
    try:
        media_type = json.loads(meta_path.read_text(encoding="utf-8"))["media_type"]
        return read_cache(episode_dir, key, _extension(media_type))
    except (OSError, ValueError, KeyError, ContractError):
        return None


def write_cache(episode_dir: Path, key: str, result: SpeechResult) -> Path:
    extension = _extension(result.media_type)
    audio_path, meta_path = cache_paths(episode_dir, key, extension)
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    audio_path.write_bytes(result.audio)
    meta = {
        "media_type": result.media_type,
        "words": None if result.words is None else [w.model_dump() for w in result.words],
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return audio_path


def relative_audio_path(key: str, media_type: str) -> str:
    return f"{CACHE_DIR}/{key}{_extension(media_type)}"


def _extension(media_type: str) -> str:
    mapping = {"audio/mpeg": ".mp3", "audio/wav": ".wav", "audio/mp4": ".m4a"}
    if media_type not in mapping:
        raise ContractError(f"unsupported speech media type: {media_type}")
    return mapping[media_type]
