import json
import os

import pytest
from typer.testing import CliRunner

from tsukaima.base import ContractError
from tsukaima.cli import app
from tsukaima.env import load_env
from tsukaima.markers import MarkerRule, locate_markers, strip_markers
from tsukaima.timeline import Timeline, Word
from tsukaima.tts.align import LengthAligner
from tsukaima.tts.base import SpeechRequest, SpeechResult, TTSBackend
from tsukaima.tts.edge import EdgeBackend
from tsukaima.tts.lexicon import apply_lexicon, map_words
from tsukaima.tts.pipeline import speak_timeline
from tsukaima.tts.registry import load_backend
from tsukaima.tts.subtitles import split_subtitles

runner = CliRunner()
RULES = {
    "SUBJECT": MarkerRule(),
    "FIGURE": MarkerRule(spoken=False, target="analysis_field"),
}


def _outside_assets(tmp_path, assets_dir):
    target = tmp_path / "outside-assets"
    if not target.exists():
        target.mkdir()
        (target / "test-topic").mkdir()
        (target / "test-topic" / "episodes").mkdir()
        (target / "test-topic" / "shared").mkdir()
    return target


def test_locate_markers_keeps_strip_behavior():
    text = "[FIGURE: ranking] [SUBJECT: Alpha] leads."
    spoken, hits = locate_markers(text, RULES)
    assert spoken == strip_markers(text, RULES) == "Alpha leads."
    figure, subject = hits
    assert spoken[figure.char_offset :].startswith("Alpha")
    assert spoken[subject.char_offset : subject.char_offset + len(subject.name)] == "Alpha"


def test_unknown_backend(topic, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "nope")
    with pytest.raises(ContractError, match="unknown TTS backend"):
        load_backend(topic)


def test_topic_without_speech_still_loads(topics_dir, builtin):
    path = topics_dir / "test-topic" / "topic.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("speech")
    path.write_text(json.dumps(data), encoding="utf-8")
    from tsukaima.topic import load_topic

    topic = load_topic(topics_dir, "test-topic", builtin)
    assert topic.speech is None
    assert topic.resolved_speech().speakers["host"].backends["edge"].voice
    name, backend = load_backend(topic)
    assert name == "edge"
    assert backend.capabilities("en-US-AndrewNeural").word_timestamps


def _contract(backend: TTSBackend, voice: str) -> SpeechResult:
    caps = backend.capabilities(voice)
    result = backend.synthesize(SpeechRequest(text="Hello there.", language="en", voice=voice))
    assert result.audio
    if caps.word_timestamps:
        assert result.words
    return result


def test_fake_backend_contract(topic, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")
    _, backend = load_backend(topic)
    _contract(backend, "test")


@pytest.mark.skipif(os.environ.get("TSUKAIMA_TTS_TEST") != "1", reason="set TSUKAIMA_TTS_TEST=1")
def test_edge_backend_contract():
    _contract(EdgeBackend(), "en-US-AndrewNeural")


def test_aligner_estimates_words(tmp_path):
    path = tmp_path / "a.wav"
    path.write_bytes(_wav(800))
    words = LengthAligner().align(path, "Hello there", "en")
    assert [w.text for w in words] == ["Hello", "there"]
    assert words[-1].end_ms == words[-1].end_ms
    assert words[0].start_ms == 0


def _wav(duration_ms: int) -> bytes:
    import io
    import wave

    buffer = io.BytesIO()
    rate = 16000
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"\x00\x00" * int(rate * duration_ms / 1000))
    return buffer.getvalue()


def test_lexicon_maps_back_to_original():
    lexicon = {"MTGWeekly": "M T G Weekly"}
    spoken = apply_lexicon("Welcome to MTGWeekly.", lexicon)
    assert spoken == "Welcome to M T G Weekly."
    words = [
        Word(text="Welcome", start_ms=0, end_ms=100),
        Word(text="to", start_ms=100, end_ms=150),
        Word(text="M", start_ms=150, end_ms=200),
        Word(text="T", start_ms=200, end_ms=250),
        Word(text="G", start_ms=250, end_ms=300),
        Word(text="Weekly", start_ms=300, end_ms=400),
    ]
    mapped = map_words("Welcome to MTGWeekly.", spoken, words, lexicon)
    assert [w.text for w in mapped] == ["Welcome", "to", "MTGWeekly."]
    assert mapped[-1].start_ms == 150
    assert mapped[-1].end_ms == 400


def test_subtitles_wrap_to_two_lines():
    words = [Word(text=f"word{i:02d}", start_ms=i * 100, end_ms=(i + 1) * 100) for i in range(20)]
    screens = split_subtitles(words, 2000)
    assert screens
    for screen in screens:
        assert screen.text.count("\n") <= 1
        assert all(len(line) <= 42 for line in screen.text.split("\n"))


def test_speak_fills_timeline(topic, timeline_data, tmp_path, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")
    assets = _outside_assets(tmp_path, None)
    timeline_data["scenes"][1]["cues"] = [
        {"action": "highlight", "target": "top", "char_offset": 0}
    ]
    timeline = speak_timeline(Timeline.model_validate(timeline_data), topic, assets)
    assert timeline.audio_path is None
    for scene in timeline.scenes:
        assert scene.audio_path
        assert scene.words
        assert scene.duration_ms
        assert scene.audio_offset_ms == 100
        assert scene.words[0].start_ms >= 100
    cue = timeline.scenes[1].cues[0]
    assert cue.at_ms is not None
    assert 0 <= cue.at_ms <= timeline.scenes[1].duration_ms
    again = speak_timeline(Timeline.model_validate(timeline_data), topic, assets)
    assert again.scenes[0].duration_ms == timeline.scenes[0].duration_ms
    assert again.scenes[0].audio_path == timeline.scenes[0].audio_path


def test_speak_rejects_unknown_speaker(topic, timeline_data, tmp_path, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")
    timeline_data["scenes"][0]["speaker"] = "guest"
    with pytest.raises(ContractError, match="unknown speaker"):
        speak_timeline(
            Timeline.model_validate(timeline_data), topic, _outside_assets(tmp_path, None)
        )


def test_speak_rejects_unknown_delivery(topic, timeline_data, tmp_path, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")
    timeline_data["scenes"][0]["delivery"] = "angry"
    with pytest.raises(ContractError, match="unknown delivery"):
        speak_timeline(
            Timeline.model_validate(timeline_data), topic, _outside_assets(tmp_path, None)
        )


def test_speak_warns_when_delivery_unsupported(topic, timeline_data, tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")
    timeline_data["scenes"][0]["delivery"] = "excited"
    speak_timeline(Timeline.model_validate(timeline_data), topic, _outside_assets(tmp_path, None))
    assert "does not support delivery" in caplog.text


def test_speak_inside_repo_is_rejected(topic, timeline_data, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")
    with pytest.raises(ContractError, match="inside the repository"):
        speak_timeline(Timeline.model_validate(timeline_data), topic, None)


def _write_speech(topics_dir, mutate):
    path = topics_dir / "test-topic" / "topic.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    from tsukaima.topic import load_topic

    return path, data, load_topic


def test_speak_without_speech_uses_default_edge(
    topics_dir, builtin, timeline_data, tmp_path, monkeypatch
):
    path = topics_dir / "test-topic" / "topic.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("speech")
    path.write_text(json.dumps(data), encoding="utf-8")
    from tsukaima.topic import load_topic
    from tsukaima.tts.base import TTSCapabilities

    topic = load_topic(topics_dir, "test-topic", builtin)

    def capabilities(self, voice: str) -> TTSCapabilities:
        return TTSCapabilities(word_timestamps=True, instructions=False, cloning=False)

    def synthesize(self, request: SpeechRequest) -> SpeechResult:
        return SpeechResult(
            audio=_wav(400),
            media_type="audio/wav",
            words=[Word(text="Hello.", start_ms=0, end_ms=400)],
        )

    monkeypatch.setattr(EdgeBackend, "capabilities", capabilities)
    monkeypatch.setattr(EdgeBackend, "synthesize", synthesize)
    timeline = speak_timeline(
        Timeline.model_validate(timeline_data), topic, _outside_assets(tmp_path, None)
    )
    assert timeline.scenes[0].audio_path
    assert timeline.scenes[0].words


def test_m4a_cache_is_reused(topics_dir, builtin, timeline_data, tmp_path, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")

    def mutate(data):
        data["speech"]["backends"]["fake"]["config"]["media_type"] = "audio/mp4"

    _, _, load_topic = _write_speech(topics_dir, mutate)
    topic = load_topic(topics_dir, "test-topic", builtin)
    assets = _outside_assets(tmp_path, None)
    first = speak_timeline(Timeline.model_validate(timeline_data), topic, assets)
    speech_dir = assets / "test-topic" / "episodes" / "one" / "speech"
    cached = next(speech_dir.glob("*.m4a"))
    stamp = cached.stat().st_mtime_ns
    second = speak_timeline(Timeline.model_validate(timeline_data), topic, assets)
    assert first.scenes[0].audio_path == second.scenes[0].audio_path
    assert first.scenes[0].audio_path.endswith(".m4a")
    assert cached.stat().st_mtime_ns == stamp


def test_speak_passes_model_and_rate(topics_dir, builtin, timeline_data, tmp_path, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")

    def mutate(data):
        fake = data["speech"]["speakers"]["host"]["backends"]["fake"]
        fake["model"] = "demo"
        fake["rate"] = 1.25

    _, _, load_topic = _write_speech(topics_dir, mutate)
    topic = load_topic(topics_dir, "test-topic", builtin)
    seen: dict[str, SpeechRequest] = {}
    _, backend = load_backend(topic)
    original = backend.synthesize

    def wrapped(request: SpeechRequest) -> SpeechResult:
        seen["request"] = request
        return original(request)

    backend.synthesize = wrapped  # type: ignore[method-assign]
    monkeypatch.setattr(
        "tsukaima.tts.pipeline.load_backend", lambda topic, name=None: (name or "fake", backend)
    )
    speak_timeline(Timeline.model_validate(timeline_data), topic, _outside_assets(tmp_path, None))
    assert seen["request"].model == "demo"
    assert seen["request"].rate == 1.25


def test_speak_uses_topic_aligner(topics_dir, builtin, timeline_data, tmp_path, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")

    def mutate(data):
        data["speech"]["backends"]["fake"]["config"]["with_words"] = False
        data["speech"]["aligner"] = {"entry": "align:FakeAligner", "config": {}}

    _, _, load_topic = _write_speech(topics_dir, mutate)
    topic = load_topic(topics_dir, "test-topic", builtin)
    timeline = speak_timeline(
        Timeline.model_validate(timeline_data), topic, _outside_assets(tmp_path, None)
    )
    assert timeline.scenes[0].words
    assert timeline.scenes[0].words_estimated
    assert timeline.scenes[0].words[0].start_ms == 107


def test_unknown_aligner(topics_dir, builtin, monkeypatch):
    def mutate(data):
        data["speech"]["aligner"] = "nope"

    _, _, load_topic = _write_speech(topics_dir, mutate)
    topic = load_topic(topics_dir, "test-topic", builtin)
    from tsukaima.tts.registry import load_aligner

    with pytest.raises(ContractError, match="unknown aligner"):
        load_aligner(topic)


def test_speak_aligns_when_backend_has_no_timestamps(
    topics_dir, builtin, timeline_data, tmp_path, monkeypatch
):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")

    def mutate(data):
        data["speech"]["backends"]["fake"]["config"]["with_words"] = False

    _, _, load_topic = _write_speech(topics_dir, mutate)
    topic = load_topic(topics_dir, "test-topic", builtin)
    timeline = speak_timeline(
        Timeline.model_validate(timeline_data), topic, _outside_assets(tmp_path, None)
    )
    assert timeline.scenes[0].words
    assert timeline.scenes[0].words_estimated


def test_speak_rejects_long_narration(topics_dir, builtin, timeline_data, tmp_path, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")

    def mutate(data):
        data["speech"]["backends"]["fake"]["config"]["max_chars"] = 3

    _, _, load_topic = _write_speech(topics_dir, mutate)
    topic = load_topic(topics_dir, "test-topic", builtin)
    with pytest.raises(ContractError, match="allows at most 3"):
        speak_timeline(
            Timeline.model_validate(timeline_data), topic, _outside_assets(tmp_path, None)
        )


def test_cli_speak(topic, topics_dir, fixtures, tmp_path, monkeypatch):
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")
    assets = _outside_assets(tmp_path, None)
    out = tmp_path / "aligned.json"
    result = runner.invoke(
        app,
        [
            "speak",
            "--fixture",
            str(fixtures / "timeline.json"),
            "--out",
            str(out),
            "--topics-dir",
            str(topics_dir),
            "--assets-dir",
            str(assets),
        ],
    )
    assert result.exit_code == 0, result.output
    assert out.is_file()
    assert out.with_suffix(".srt").is_file()
    aligned = Timeline.from_file(out)
    assert aligned.scenes[0].words


def test_load_env_does_not_override(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("TSUKAIMA_TTS_BACKEND=fake\nEMPTY=\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TSUKAIMA_TTS_BACKEND", raising=False)
    load_env(tmp_path)
    assert os.environ["TSUKAIMA_TTS_BACKEND"] == "fake"
    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "edge")
    load_env(tmp_path)
    assert os.environ["TSUKAIMA_TTS_BACKEND"] == "edge"


def test_edge_mocked(monkeypatch):
    class FakeCommunicate:
        def __init__(self, text, voice, rate="+0%", boundary="SentenceBoundary"):
            assert boundary == "WordBoundary"
            self.text = text

        def stream_sync(self):
            yield {"type": "audio", "data": b"ID3fake"}
            yield {"type": "WordBoundary", "offset": 0, "duration": 5_000_000, "text": "Hello"}

    monkeypatch.setattr("tsukaima.tts.edge.edge_tts.Communicate", FakeCommunicate)
    result = EdgeBackend().synthesize(
        SpeechRequest(text="Hello", language="en", voice="en-US-AndrewNeural")
    )
    assert result.words[0].end_ms == 500
