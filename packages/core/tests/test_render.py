import json
import os
import shutil
import subprocess

import pytest
from typer.testing import CliRunner

from tsukaima import codegen, render
from tsukaima.base import ContractError
from tsukaima.cli import app
from tsukaima.timeline import Timeline

runner = CliRunner()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda s: s[0].update(segment="x"), "unknown segment"),
        (lambda s: s[0].update(template="x"), "unknown template"),
        (lambda s: s[0].update(transition="x"), "unknown transition"),
        (lambda s: s[0].update(template="planned"), "not implemented"),
        (lambda s: s[0].update(template="bars"), "needs a chart visual"),
        (lambda s: s[0]["visuals"][0].update(kind="x"), "unknown visual kind"),
        (lambda s: s[0].update(duration_ms=None, duration_frames=None), "no duration"),
        (lambda s: s[1]["visuals"][0].update(data={"values": "many"}), r"\$\.values"),
        (lambda s: s[2]["visuals"][1].update(role="middle"), "role right"),
        (lambda s: s[2]["visuals"][1].pop("asset_id"), "needs an asset_id"),
    ],
)
def test_prepare_rejects_unrenderable_scenes(topic, media, timeline_data, change, message):
    change(timeline_data["scenes"])
    with pytest.raises(ContractError, match=message):
        render.prepare_timeline(Timeline.model_validate(timeline_data), topic, media)


def test_prepare_checks_media_type(topic, media, timeline_data):
    timeline_data["assets"]["host"]["media_type"] = "audio/mpeg"
    with pytest.raises(ContractError, match="not an image"):
        render.prepare_timeline(Timeline.model_validate(timeline_data), topic, media)


def test_prepare_fills_frames(topic, media, timeline_data):
    del timeline_data["scenes"][0]["duration_frames"]
    timeline = render.prepare_timeline(Timeline.model_validate(timeline_data), topic, media)
    assert timeline.scenes[0].duration_frames == 30


@pytest.mark.parametrize("scope", ["episode", "shared"])
def test_prepare_rejects_missing_and_escaping_media(topic, media, timeline_data, tmp_path, scope):
    timeline = Timeline.model_validate(timeline_data)
    path = media.root(scope) / timeline.media_paths(scope)[0]
    shutil.move(path, tmp_path / "moved")
    with pytest.raises(ContractError, match="not found"):
        render.prepare_timeline(timeline, topic, media)
    path.symlink_to(tmp_path / "moved")
    with pytest.raises(ContractError, match="outside"):
        render.prepare_timeline(timeline, topic, media)


def test_cli_render_with_external_topics(root, topics_dir, fixtures, monkeypatch):
    calls = []
    monkeypatch.setattr(render, "run_remotion", lambda *args: calls.append(args))
    args = ["render", "--fixture", str(fixtures / "timeline.json")]
    result = runner.invoke(app, [*args, "--topics-dir", str(topics_dir)])
    assert result.exit_code == 0, result.output
    assert calls[0][2].theme.colors.accent == "#ff0000"
    assert calls[0][4] == root / "outputs" / "test-topic" / "one.mp4"

    monkeypatch.setenv("TSUKAIMA_TOPICS_DIR", str(topics_dir))
    assert runner.invoke(app, args).exit_code == 0


def test_cli_reports_renderer_failure(topics_dir, fixtures, monkeypatch):
    def fail(*args):
        raise render.RenderError("boom")

    monkeypatch.setattr(render, "run_remotion", fail)
    args = ["render", "--fixture", str(fixtures / "timeline.json"), "--topics-dir", str(topics_dir)]
    result = runner.invoke(app, args)
    assert result.exit_code == 1
    assert "boom" in result.stderr


def test_cli_preview(topics_dir, fixtures, monkeypatch):
    calls = []
    monkeypatch.setattr("tsukaima.cli.preview_fixture", lambda *args: calls.append(args))
    path = fixtures / "timeline.json"
    result = runner.invoke(
        app, ["preview", "--fixture", str(path), "--topics-dir", str(topics_dir)]
    )
    assert result.exit_code == 0, result.output
    assert calls == [(path, topics_dir, None)]


def test_generated_contracts_are_current(render_dir):
    current = (render_dir / codegen.OUTPUT).read_text(encoding="utf-8")
    assert current == codegen.generate(), "run: uv run python -m tsukaima.codegen"


@pytest.mark.skipif(
    os.environ.get("TSUKAIMA_RENDER_TEST") != "1" or shutil.which("ffprobe") is None,
    reason="set TSUKAIMA_RENDER_TEST=1 to run the real render",
)
def test_real_render(topics_dir, fixtures, tmp_path):
    out = render.render_fixture(fixtures / "timeline.json", tmp_path / "out.mp4", topics_dir)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    video = json.loads(probe.stdout)["streams"][0]
    assert (video["width"], video["height"]) == (640, 360)
    assert abs(float(video["duration"]) - 3) < 0.1


@pytest.mark.skipif(
    os.environ.get("TSUKAIMA_RENDER_TEST") != "1" or shutil.which("ffprobe") is None,
    reason="set TSUKAIMA_RENDER_TEST=1 to run the real render",
)
def test_spoken_render_keeps_padding_and_cues(
    topic, topics_dir, fixtures, assets_dir, tmp_path, monkeypatch
):
    from tsukaima.timeline import Cue
    from tsukaima.tts.pipeline import speak_timeline

    monkeypatch.setenv("TSUKAIMA_TTS_BACKEND", "fake")
    timeline = Timeline.from_file(fixtures / "timeline.json")
    timeline.scenes[1].cues = [Cue(action="highlight", target="top", char_offset=0)]
    aligned = speak_timeline(timeline, topic, assets_dir)
    aligned_path = tmp_path / "aligned.json"
    aligned_path.write_text(aligned.model_dump_json(), encoding="utf-8")
    out = render.render_fixture(aligned_path, tmp_path / "spoken.mp4", topics_dir, assets_dir)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    video = next(s for s in json.loads(probe.stdout)["streams"] if s["codec_type"] == "video")
    audio = next(s for s in json.loads(probe.stdout)["streams"] if s["codec_type"] == "audio")
    expected = aligned.total_frames() / aligned.fps
    assert abs(float(video["duration"]) - expected) < 0.15
    assert abs(float(audio["duration"]) - expected) < 0.2
    frame_dir = tmp_path / "frames"
    frame_dir.mkdir()
    # Rank scene starts after the 1s intro plus padding; cue highlight should appear.
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(out),
            "-vf",
            "select=eq(n\\,40)",
            "-vframes",
            "1",
            str(frame_dir / "cue.png"),
        ],
        check=True,
        capture_output=True,
    )
    assert (frame_dir / "cue.png").is_file()
