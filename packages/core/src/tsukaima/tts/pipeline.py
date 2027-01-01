"""Synthesize scene narration and write an aligned timeline."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from tsukaima.assets import topic_assets_dir
from tsukaima.base import ContractError
from tsukaima.markers import strip_markers
from tsukaima.paths import default_output_dir, find_checkout, find_topics_dir
from tsukaima.templates import discover_templates
from tsukaima.timeline import Cue, Scene, Timeline, Word, frames_for
from tsukaima.topic import Topic, load_topic
from tsukaima.tts.base import Aligner, SpeechRequest, TTSBackend
from tsukaima.tts.cache import cache_key, read_cached, relative_audio_path, write_cache
from tsukaima.tts.lexicon import apply_lexicon, load_lexicon, map_words
from tsukaima.tts.probe import probe_duration_ms
from tsukaima.tts.registry import load_aligner, load_backend
from tsukaima.tts.speech import Speaker, SpeakerBackend, SpeechConfig
from tsukaima.tts.subtitles import episode_srt, split_subtitles

logger = logging.getLogger(__name__)
ALIGNED_TIMELINE_NAME = "06-timeline.aligned.json"


def speak_fixture(
    fixture: Path,
    out: Path | None = None,
    topics_dir: Path | None = None,
    assets_dir: Path | None = None,
) -> Path:
    timeline = Timeline.from_file(fixture)
    topics = find_topics_dir(topics_dir)
    if topics is None:
        raise ContractError("cannot find a topics directory; pass --topics-dir")
    from tsukaima.paths import find_render_dir

    render_dir = find_render_dir()
    builtin = discover_templates(render_dir / "templates") if render_dir else None
    topic = load_topic(topics, timeline.topic_id, builtin)
    aligned = speak_timeline(timeline, topic, assets_dir)
    target = (out or _default_out(timeline)).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(aligned.model_dump_json(indent=2) + "\n", encoding="utf-8")
    srt = target.with_suffix(".srt")
    srt.write_text(episode_srt(aligned.scenes), encoding="utf-8")
    return target


def speak_timeline(timeline: Timeline, topic: Topic, assets_dir: Path | None = None) -> Timeline:
    speech = topic.resolved_speech()
    backend_name, backend = load_backend(topic)
    aligner = load_aligner(topic)
    episode_dir = _episode_dir(timeline, assets_dir)
    lexicon = load_lexicon(topic.directory / speech.lexicon if speech.lexicon is not None else None)
    warned = False
    aligned = timeline.model_copy(deep=True)
    aligned.audio_path = None
    for scene in aligned.scenes:
        warned = _speak_scene(
            scene,
            aligned,
            topic,
            speech,
            backend_name,
            backend,
            aligner,
            episode_dir,
            lexicon,
            warned,
        )
    return aligned


def _speak_scene(
    scene: Scene,
    timeline: Timeline,
    topic: Topic,
    speech: SpeechConfig,
    backend_name: str,
    backend: TTSBackend,
    aligner: Aligner,
    episode_dir: Path,
    lexicon: dict[str, str],
    warned: bool,
) -> bool:
    speaker_id = scene.speaker or speech.default_speaker
    speaker = _speaker(speech, speaker_id, scene.id)
    if scene.delivery is not None and scene.delivery not in speaker.styles:
        raise ContractError(
            f"scene {scene.id} uses unknown delivery {scene.delivery!r} for speaker {speaker_id}"
        )
    narration = scene.narration
    if topic.script_style.markers and "[" in narration:
        narration = strip_markers(narration, topic.script_style.markers)
        scene.narration = narration
    if not narration.strip():
        if scene.duration_ms is None:
            raise ContractError(f"scene {scene.id} has empty narration and no duration")
        scene.audio_path = None
        scene.words = []
        scene.subtitles = []
        scene.duration_frames = frames_for(scene.duration_ms, timeline.fps)
        _fill_cues(scene)
        return warned

    voice_cfg = _voice(speaker, backend_name, speaker_id, scene.id)
    voice = _resolved_voice(voice_cfg)
    instruction = speaker.styles.get(scene.delivery) if scene.delivery else None
    caps = backend.capabilities(voice)
    if instruction and not caps.instructions:
        if not warned:
            logger.warning(
                "TTS backend %s does not support delivery instructions; ignoring them",
                backend_name,
            )
        warned = True
        instruction = None
    spoken = apply_lexicon(narration, lexicon)
    if caps.max_chars is not None and len(spoken) > caps.max_chars:
        raise ContractError(
            f"scene {scene.id} narration is {len(spoken)} characters; "
            f"backend {backend_name} allows at most {caps.max_chars}"
        )
    request = SpeechRequest(
        text=spoken,
        language=topic.language,
        voice=voice,
        instruction=instruction,
        rate=voice_cfg.rate,
        model=voice_cfg.model,
        options=voice_cfg.options,
    )
    key = cache_key(
        backend_name,
        request,
        extra={"speaker": speaker_id},
    )
    cached = read_cached(episode_dir, key)
    if cached is None:
        result = backend.synthesize(request)
        write_cache(episode_dir, key, result)
        cached = result
        audio_path = episode_dir / relative_audio_path(key, result.media_type)
    else:
        audio_path = episode_dir / relative_audio_path(key, cached.media_type)

    duration = probe_duration_ms(audio_path)
    estimated = False
    raw_words = cached.words
    if not caps.word_timestamps or not raw_words:
        raw_words = aligner.align(audio_path, spoken, topic.language)
        estimated = True
    words = map_words(narration, spoken, raw_words, lexicon)
    before = speech.padding_ms.before
    after = speech.padding_ms.after
    shifted = [
        Word(text=w.text, start_ms=w.start_ms + before, end_ms=w.end_ms + before) for w in words
    ]
    scene.audio_path = relative_audio_path(key, cached.media_type)
    scene.audio_offset_ms = before
    scene.duration_ms = before + duration + after
    scene.duration_frames = frames_for(scene.duration_ms, timeline.fps)
    scene.words = shifted
    scene.words_estimated = estimated
    scene.subtitles = split_subtitles(shifted, scene.duration_ms)
    _fill_cues(scene)
    return warned


def _fill_cues(scene: Scene) -> None:
    if not scene.cues or scene.duration_ms is None:
        return
    filled: list[Cue] = []
    for cue in scene.cues:
        at_ms = cue.at_ms
        if at_ms is None:
            at_ms = _cue_time(scene, cue.char_offset)
        at_ms = min(max(at_ms, 0), scene.duration_ms)
        filled.append(cue.model_copy(update={"at_ms": at_ms}))
    filled.sort(key=lambda c: (c.at_ms or 0, c.char_offset))
    scene.cues = filled


def _cue_time(scene: Scene, char_offset: int) -> int:
    if scene.words:
        consumed = 0
        for word in scene.words:
            start = scene.narration.find(word.text, consumed)
            if start < 0:
                start = consumed
            if char_offset <= start + len(word.text):
                return word.start_ms
            consumed = start + len(word.text)
        return scene.words[-1].end_ms
    length = max(len(scene.narration), 1)
    return round(char_offset / length * (scene.duration_ms or 0))


def _speaker(speech: SpeechConfig, speaker_id: str, scene_id: str) -> Speaker:
    speaker = speech.speakers.get(speaker_id)
    if speaker is None:
        raise ContractError(f"scene {scene_id} uses unknown speaker {speaker_id!r}")
    return speaker


def _voice(speaker: Speaker, backend: str, speaker_id: str, scene_id: str) -> SpeakerBackend:
    voice = speaker.backends.get(backend)
    if voice is None:
        raise ContractError(
            f"scene {scene_id} speaker {speaker_id} has no voice for backend {backend}"
        )
    return voice


def _resolved_voice(config: SpeakerBackend) -> str:
    if config.voice_env:
        value = os.environ.get(config.voice_env, "").strip()
        if value:
            return value
    return config.voice


def _episode_dir(timeline: Timeline, assets_dir: Path | None) -> Path:
    home = topic_assets_dir(timeline.topic_id, assets_dir)
    if home is None:
        raise ContractError(
            f"no asset directory for {timeline.topic_id}; link one into assets/ or set "
            "TSUKAIMA_ASSETS_DIR"
        )
    checkout = find_checkout()
    if checkout is not None and home.is_relative_to(checkout.resolve()):
        raise ContractError(
            f"assets of {timeline.topic_id} are inside the repository; "
            "speech files need a directory outside it"
        )
    episode = home / "episodes" / timeline.episode_id
    if episode.exists() and episode.resolve() != episode:
        raise ContractError(f"{episode} must be a real directory inside {home}")
    episode.mkdir(parents=True, exist_ok=True)
    return episode


def _default_out(timeline: Timeline) -> Path:
    return default_output_dir() / timeline.topic_id / timeline.episode_id / ALIGNED_TIMELINE_NAME
