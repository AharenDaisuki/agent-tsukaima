"""Look up a TTS backend or aligner by name."""

import os

from tsukaima.base import ContractError
from tsukaima.sources import SourceSpec, load_source
from tsukaima.topic import Topic
from tsukaima.tts.align import LengthAligner
from tsukaima.tts.base import Aligner, TTSBackend
from tsukaima.tts.edge import EdgeBackend
from tsukaima.tts.speech import SpeechConfig

BACKEND_ENV = "TSUKAIMA_TTS_BACKEND"
DEFAULT_BACKEND = "edge"
DEFAULT_ALIGNER = "length"

_BUILTINS: dict[str, type] = {"edge": EdgeBackend}
_ALIGNERS: dict[str, type] = {"length": LengthAligner}


def selected_backend() -> str:
    return os.environ.get(BACKEND_ENV, DEFAULT_BACKEND) or DEFAULT_BACKEND


def _speech(topic: Topic) -> SpeechConfig:
    return topic.resolved_speech()


def load_backend(topic: Topic, name: str | None = None) -> tuple[str, TTSBackend]:
    """Return the backend name and instance. Topic backends override built-ins."""
    backend_name = name or selected_backend()
    speech = _speech(topic)
    if backend_name in speech.backends:
        instance = load_source(topic.directory, speech.backends[backend_name], TTSBackend)
        return backend_name, instance
    factory = _BUILTINS.get(backend_name)
    if factory is None:
        known = sorted({*_BUILTINS, *speech.backends})
        raise ContractError(f"unknown TTS backend {backend_name!r}; available: {', '.join(known)}")
    return backend_name, factory()


def load_aligner(topic: Topic) -> Aligner:
    """Return the topic aligner, or the builtin length estimator."""
    spec = _speech(topic).aligner
    if spec is None or spec == DEFAULT_ALIGNER:
        return LengthAligner()
    if isinstance(spec, str):
        factory = _ALIGNERS.get(spec)
        if factory is None:
            known = ", ".join(sorted(_ALIGNERS))
            raise ContractError(f"unknown aligner {spec!r}; available: {known}")
        return factory()
    if isinstance(spec, SourceSpec):
        return load_source(topic.directory, spec, Aligner)
    raise ContractError(f"unknown aligner {spec!r}; available: {DEFAULT_ALIGNER}")
