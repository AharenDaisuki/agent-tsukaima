"""Checks that apply to every topic in the repository."""

import os
import re
from pathlib import Path

import pytest

from tsukaima.analysis import Analysis
from tsukaima.base import resolve_schema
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
ANALYSIS_FIXTURES = sorted((ROOT / "fixtures").glob("*/episodes/*/analysis.json"))
TEST_FIXTURES = [p for p in FIXTURES if p.parents[2].name == TEST_TOPIC]
FIXTURE_IDS = [f"{p.parents[2].name}/{p.parent.name}" for p in FIXTURES]
ANALYSIS_IDS = [f"{p.parents[2].name}/{p.parent.name}" for p in ANALYSIS_FIXTURES]
TEXT_SUFFIXES = {".py", ".ts", ".tsx", ".mjs", ".json", ".toml", ".md"}
PAD_CHAR = "x"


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


@pytest.mark.parametrize("analysis_path", ANALYSIS_FIXTURES, ids=ANALYSIS_IDS)
def test_max_length_fields_still_bind(analysis_path):
    topic = _load(analysis_path.parents[2].name)
    analysis = Analysis.from_file(analysis_path)
    expanded = _expand_bounded_strings(analysis, topic)
    expanded.validate_for(topic)
    build_candidates(topic, expanded)


def test_default_sample_uses_builtin_templates():
    sample = Timeline.from_file(RENDER / "sample" / "timeline.json")
    builtin = discover_templates(RENDER / "templates")
    for scene in sample.scenes:
        builtin.get(scene.template).check_scene(scene, sample.assets)


def _expand_bounded_strings(analysis: Analysis, topic) -> Analysis:
    schema = resolve_schema(
        topic.analysis_schema,
        base_path=topic.directory / "analysis.schema.json",
        root=topic.directory,
    )
    entity_names = {entity.name for entity in analysis.entities}
    limits: dict[str, int] = {}
    _collect_name_limits(analysis.fields, schema, entity_names, limits)
    rename = {
        name: _pad(name, limits[name], index) for index, name in enumerate(sorted(limits), start=1)
    }
    expanded = analysis.model_copy(deep=True)
    expanded.fields = _expand_value(analysis.fields, schema, rename)
    for entity in expanded.entities:
        if entity.name in rename:
            entity.name = rename[entity.name]
    return expanded


def _collect_name_limits(
    value, schema: dict, entity_names: set[str], limits: dict[str, int]
) -> None:
    kind = schema.get("type")
    if kind == "object" and isinstance(value, dict):
        properties = schema.get("properties") or {}
        for key, item in value.items():
            if key in properties:
                _collect_name_limits(item, properties[key], entity_names, limits)
        return
    if kind == "array" and isinstance(value, list):
        item_schema = schema.get("items") or {}
        for item in value:
            _collect_name_limits(item, item_schema, entity_names, limits)
        return
    if isinstance(value, str) and value in entity_names and "maxLength" in schema:
        current = limits.get(value)
        limits[value] = (
            schema["maxLength"] if current is None else min(current, schema["maxLength"])
        )


def _expand_value(value, schema: dict, rename: dict[str, str]):
    kind = schema.get("type")
    if kind == "object" and isinstance(value, dict):
        properties = schema.get("properties") or {}
        return {
            key: _expand_value(item, properties[key], rename) if key in properties else item
            for key, item in value.items()
        }
    if kind == "array" and isinstance(value, list):
        item_schema = schema.get("items") or {}
        return [_expand_value(item, item_schema, rename) for item in value]
    if isinstance(value, str) and "maxLength" in schema:
        if value in rename:
            return rename[value]
        return _pad(value, schema["maxLength"], 0)
    return value


def _pad(text: str, length: int, index: int) -> str:
    token = f"{index}-" if index else ""
    if len(token) >= length:
        return token[:length]
    prefix = text[: max(0, length - len(token))]
    filled = f"{prefix}{token}"
    if len(filled) < length:
        filled += PAD_CHAR * (length - len(filled))
    return filled[:length]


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
