"""Checks that apply to every topic in the repository."""

import os
import re
from pathlib import Path

import pytest

from tsukaima.analysis import Analysis
from tsukaima.bindings import build_candidates
from tsukaima.checks import run_checks
from tsukaima.render import load_for_render, prepare_timeline
from tsukaima.templates import discover_templates
from tsukaima.theme import load_theme
from tsukaima.timeline import Timeline
from tsukaima.topic import list_topics, load_topic

ROOT = Path(__file__).resolve().parents[3]
TOPICS = ROOT / "topics"
RENDER = ROOT / "packages" / "render"
ASSETS = ROOT / "assets"
TEST_TOPIC = "test-topic"
TOPIC_IDS = list_topics(TOPICS)
FIXTURES = sorted((ROOT / "fixtures").glob("*/episodes/*/timeline.json"))
TEST_FIXTURES = [p for p in FIXTURES if p.parents[2].name == TEST_TOPIC]
FIXTURE_IDS = [f"{p.parents[2].name}/{p.parent.name}" for p in FIXTURES]
TEXT_SUFFIXES = {".py", ".ts", ".tsx", ".mjs", ".json", ".toml", ".md"}


def _load(topic_id):
    return load_topic(TOPICS, topic_id, discover_templates(RENDER / "templates"))


@pytest.mark.parametrize("topic_id", TOPIC_IDS)
def test_topic_is_valid(topic_id):
    topic = _load(topic_id)
    load_theme(RENDER / "theme.default.json", topic.directory / "theme.json")


@pytest.mark.parametrize("fixture", TEST_FIXTURES, ids=lambda p: p.parent.name)
def test_fixture_media_exists(fixture):
    """Only the test topic's media belongs to the repository."""
    load_for_render(fixture, TOPICS, ASSETS)


@pytest.mark.parametrize("fixture", FIXTURES, ids=FIXTURE_IDS)
def test_fixture_is_valid(fixture):
    timeline = Timeline.from_file(fixture)
    assert (timeline.topic_id, timeline.episode_id) == (
        fixture.parents[2].name,
        fixture.parent.name,
    )
    topic = _load(timeline.topic_id)
    prepared = prepare_timeline(timeline, topic, None)
    analysis_path, script_path = fixture.with_name("analysis.json"), fixture.with_name("script.md")
    if analysis_path.is_file():
        analysis = Analysis.from_file(analysis_path)
        analysis.validate_for(topic)
        if script_path.is_file():
            analysis.check_markers(script_path.read_text(encoding="utf-8"), topic)
        build_candidates(topic, analysis)
        issues = run_checks(topic, prepared, analysis)
        assert not [i for i in issues if i.severity == "error"]


def test_default_sample_uses_builtin_templates():
    sample = Timeline.from_file(RENDER / "sample" / "timeline.json")
    builtin = discover_templates(RENDER / "templates")
    for scene in sample.scenes:
        builtin.get(scene.template).check_scene(scene, sample.assets)


def _base_files():
    for package in (ROOT / "packages" / "core", RENDER):
        for directory, dirs, files in os.walk(package):
            dirs[:] = [d for d in dirs if d not in ("node_modules", "__pycache__")]
            for name in files:
                path = Path(directory) / name
                if path.suffix in TEXT_SUFFIXES and name != "registry.gen.ts":
                    yield path


@pytest.mark.parametrize("topic_id", [t for t in TOPIC_IDS if t != TEST_TOPIC])
def test_base_does_not_mention_topic(topic_id):
    pattern = re.compile(rf"(?<![\w-]){re.escape(topic_id)}(?![\w-])")
    offenders = [str(p) for p in _base_files() if pattern.search(p.read_text(encoding="utf-8"))]
    assert not offenders, f"the base must not reference topic {topic_id}: {offenders}"
