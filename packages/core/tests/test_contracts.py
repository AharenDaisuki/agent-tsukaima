import json
from datetime import date

import pytest
from pydantic import ValidationError

from tsukaima.analysis import Analysis
from tsukaima.base import ContractError, read_json
from tsukaima.episode import DurationRange, EpisodeSpec
from tsukaima.markers import MarkerRule, parse_markers, strip_markers
from tsukaima.sources import DataSource, DateWindow, SourceSpec, load_source
from tsukaima.theme import load_theme
from tsukaima.timeline import Timeline, frames_for
from tsukaima.topic import list_topics, load_topic


def edit(path, change):
    data = read_json(path)
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_topic_discovery(topics_dir, topic):
    assert list_topics(topics_dir) == ["test-topic"]
    assert topic.scene_templates.ids() == {"title", "closing", "bars", "pair", "planned"}
    assert "planned" not in topic.scene_templates.implemented_ids()


def test_missing_topic(tmp_path):
    with pytest.raises(ContractError, match="not found"):
        load_topic(tmp_path, "nope")


def test_topic_template_overrides_builtin(topics_dir, builtin):
    override = topics_dir / "test-topic" / "templates" / "title"
    override.mkdir()
    (override / "template.json").write_text('{"schema_version": 1, "description": "Mine."}')
    template = load_topic(topics_dir, "test-topic", builtin).scene_templates.get("title")
    assert template.description == "Mine." and not template.implemented


@pytest.mark.parametrize(
    ("name", "change", "message"),
    [
        ("segments.json", lambda d: d["segments"][0]["templates"].append("x"), "unknown template"),
        ("segments.json", lambda d: d.update(schema_version=2), "unsupported"),
        (
            "segments.json",
            lambda d: d["segments"][0].update(bindings={"pair": "hooks:pair"}),
            "does not list",
        ),
        ("topic.json", lambda d: d.update(checks={"x": "no-colon"}), "pattern"),
        (
            "topic.json",
            lambda d: d["script_style"]["markers"]["FIGURE"].update(asset="optional"),
            "target an entity",
        ),
        (
            "topic.json",
            lambda d: d["sources"]["assets"]["images"].update(kinds=["GROUP"]),
            "not a marker with assets",
        ),
        ("topic.json", lambda d: d.update(schema_version=2), "unsupported"),
        ("topic.json", lambda d: d["visual_kinds"].update(image="text"), "built in"),
        ("topic.json", lambda d: d.update(visual_kinds={}), "unknown visual kind"),
        ("templates/bars/template.json", lambda d: d.update(schema_version=0), "unsupported"),
    ],
)
def test_topic_rejects_bad_config(topics_dir, builtin, name, change, message):
    edit(topics_dir / "test-topic" / name, change)
    with pytest.raises(ValidationError, match=message):
        load_topic(topics_dir, "test-topic", builtin)


def test_declared_transitions_need_implementation(topics_dir, builtin):
    (topics_dir / "test-topic" / "templates" / "_transitions.ts").unlink()
    with pytest.raises(ContractError, match="_transitions.ts"):
        load_topic(topics_dir, "test-topic", builtin)


def test_episode_checks(topic):
    spec = topic.episode
    assert spec.accepts_duration(60) and spec.accepts_duration(120)
    assert not spec.accepts_duration(40) and not spec.accepts_duration(121)
    assert spec.missing_segments([None, "ranking"]) == ["highlight"]


def test_episode_sorts_and_rejects_duplicates(topic):
    segments = list(reversed(topic.episode.segments))
    duration = topic.episode.target_duration_sec
    spec = EpisodeSpec(target_duration_sec=duration, segments=segments)
    assert spec.segments[0].id == "ranking"
    with pytest.raises(ValidationError, match="duplicate"):
        EpisodeSpec(target_duration_sec=duration, segments=segments * 2)
    with pytest.raises(ValidationError):
        DurationRange(min=100, max=50)


def test_optional_segments(topic, analysis_data):
    fields = analysis_data["fields"]
    covered = ["ranking", "highlight"]
    spec = topic.episode
    assert [s.id for s in Analysis.model_validate(analysis_data).validate_for(topic)] == covered
    assert spec.unexpected_segments([*covered, "extra"], fields) == ["extra"]

    fields["extra_a"] = "a"
    with pytest.raises(ContractError, match="extra_b"):
        spec.active_segments(fields)
    fields["extra_b"] = "b"
    assert spec.missing_segments(covered, fields) == ["extra"]


def test_required_fields(topic, analysis_data):
    analysis_data["fields"]["highlights"] = []  # the schema allows this to be empty
    Analysis.model_validate(analysis_data).validate_for(topic)
    analysis_data["fields"]["ranking"] = []
    with pytest.raises(ContractError, match="ranking"):
        Analysis.model_validate(analysis_data).validate_for(topic)
    del analysis_data["fields"]["ranking"]
    with pytest.raises(ContractError, match="missing required fields: ranking"):
        Analysis.model_validate(analysis_data).validate_for(topic)


def test_analysis_rejects_duplicate_entity_names(analysis_data):
    analysis_data["entities"].append({"id": "alpha-2", "kind": "SUBJECT", "name": "Alpha"})
    with pytest.raises(ValidationError, match="duplicate entity name"):
        Analysis.model_validate(analysis_data)


def test_analysis_enforces_language(topic, analysis_data):
    analysis_data["language"] = "fr"
    with pytest.raises(ContractError, match="language"):
        Analysis.model_validate(analysis_data).validate_for(topic)


def test_markers(topic, analysis_data):
    rules = topic.script_style.markers
    text = "[FIGURE: ranking] [SUBJECT: Alpha] leads."
    assert strip_markers(text, rules) == "Alpha leads."
    analysis = Analysis.model_validate(analysis_data)
    assert len(analysis.check_markers(text, topic)) == 2
    for bad in ("[SUBJECT: Beta]", "[FIGURE: nothing]"):
        with pytest.raises(ContractError, match="unresolved"):
            analysis.check_markers(bad, topic)
    with pytest.raises(ContractError):
        parse_markers("[SUBJECT: ]")
    with pytest.raises(ContractError):
        parse_markers("[OTHER: x]", {"SUBJECT": MarkerRule()})


def test_sources(topic):
    window = DateWindow(start=date(2027, 1, 1), end=date(2027, 1, 7))
    assert topic.data_sources()["main"].get_weekly_snapshot(window).source == "source-fake"
    assert list(topic.asset_sources()) == ["images"]
    with pytest.raises(ContractError, match="cannot load"):
        load_source(topic.directory, SourceSpec(entry="nope:X"), DataSource)
    (topic.directory / "wrong.py").write_text("Wrong = dict\nVALUE = 1\n")
    with pytest.raises(ContractError, match="does not implement"):
        load_source(topic.directory, SourceSpec(entry="wrong:Wrong"), DataSource)
    with pytest.raises(ContractError, match="not callable"):
        load_source(topic.directory, SourceSpec(entry="wrong:VALUE"), DataSource)
    with pytest.raises(ValidationError):
        DateWindow(start=date(2027, 1, 8), end=date(2027, 1, 1))


def test_theme_merge(render_dir, topic):
    default = render_dir / "theme.default.json"
    base = load_theme(default)
    merged = load_theme(default, topic.directory / "theme.json")
    assert merged.colors.accent == "#ff0000"
    assert merged.colors.text == base.colors.text
    edit(topic.directory / "theme.json", lambda d: d.update(schema_version=9))
    with pytest.raises(ValidationError, match="unsupported"):
        load_theme(default, topic.directory / "theme.json")


def test_frames_round_up():
    assert frames_for(1000, 30) == 30
    assert frames_for(1001, 30) == 31


def test_timeline_allows_missing_durations(timeline_data):
    for scene in timeline_data["scenes"]:
        del scene["duration_ms"], scene["duration_frames"]
    assert Timeline.model_validate(timeline_data).total_frames() == 0


@pytest.mark.parametrize("path", ["../x.png", "/etc/passwd", "https://example.com/x.png", ""])
def test_timeline_rejects_unsafe_paths(timeline_data, path):
    timeline_data["audio_path"] = path
    with pytest.raises(ValidationError):
        Timeline.model_validate(timeline_data)


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(extra=1),
        lambda d: d.pop("schema_version"),
        lambda d: d.update(episode_id="../escape"),
        lambda d: d["assets"].clear(),
        lambda d: d["assets"]["dot"].update(media_type="png"),
        lambda d: d["scenes"][0].update(duration_frames=1),
        lambda d: d["scenes"][1].update(id="intro"),
        lambda d: d["scenes"][1]["visuals"][0].update(data={}),
        lambda d: d["scenes"][0]["visuals"][0].update(kind="image"),
        lambda d: d["scenes"][0].update(
            cues=[{"action": "highlight", "target": "x", "char_offset": 99}]
        ),
    ],
)
def test_timeline_rejects_invalid_content(timeline_data, change):
    change(timeline_data)
    with pytest.raises(ValidationError):
        Timeline.model_validate(timeline_data)
