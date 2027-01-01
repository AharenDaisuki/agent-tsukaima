from pathlib import Path

import pytest

from tsukaima.analysis import Analysis
from tsukaima.base import ContractError
from tsukaima.bindings import build_candidates
from tsukaima.episode import DurationRange
from tsukaima.markers import strip_markers
from tsukaima.render import prepare_timeline
from tsukaima.templates import discover_templates
from tsukaima.timeline import Timeline
from tsukaima.topic import load_topic

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures" / "mtg-weekly" / "episodes" / "sample"


@pytest.fixture(scope="module")
def topic():
    builtin = discover_templates(ROOT / "packages" / "render" / "templates")
    return load_topic(ROOT / "topics", "mtg-weekly", builtin)


def test_segments_and_duration(topic):
    assert topic.language == "en"
    assert topic.episode.target_duration_sec == DurationRange(min=90, max=180)
    assert [s.id for s in topic.episode.required_segments] == [
        "top8",
        "meta_share",
        "win_rate",
        "deck_iteration",
        "pickup_decklist",
        "silver_bullet",
    ]


def test_fixture_is_consistent(topic):
    analysis = Analysis.from_file(FIXTURES / "analysis.json")
    timeline = Timeline.from_file(FIXTURES / "timeline.json")
    script = (FIXTURES / "script.md").read_text(encoding="utf-8")

    assert timeline.target_duration_sec == topic.episode.target_duration_sec
    assert 30 <= timeline.total_frames() / timeline.fps <= 45
    paragraphs = [p for p in script.split("\n\n") if p.strip() and not p.startswith("#")]
    spoken = [strip_markers(p, topic.script_style.markers) for p in paragraphs]
    assert spoken == [s.narration for s in timeline.scenes]
    assert timeline.scenes[1].visuals[0].data["rows"] == analysis.fields["meta_share"]


def test_only_cards_need_assets(topic):
    needs = {kind: rule.asset for kind, rule in topic.script_style.markers.items()}
    assert needs == {"CARD": "required", "CHART": "none", "ARCHETYPE": "none"}


def test_bindings_match_fixture(topic):
    analysis = Analysis.from_file(FIXTURES / "analysis.json")
    timeline = Timeline.from_file(FIXTURES / "timeline.json")
    candidates = build_candidates(topic, analysis)
    scenes = [s for s in timeline.scenes if s.segment]
    assert len(candidates) == len(scenes)
    for candidate, scene in zip(candidates, scenes, strict=True):
        assert (candidate.segment, candidate.template) == (scene.segment, scene.template)
        [draft] = candidate.visuals
        asset_id = draft.entity.id if draft.entity else None
        assert draft.to_visual(asset_id) == scene.visuals[0]


def test_meta_share_keeps_top_six(topic):
    analysis = Analysis.from_file(FIXTURES / "analysis.json")
    rows = analysis.fields["meta_share"]
    expected = list(rows)
    analysis.fields["meta_share"] = [
        {"archetype": "Small", "share_pct": 1.0, "delta_pct": 0.0},
        *reversed(rows),
    ]
    assert build_candidates(topic, analysis)[0].visuals[0].data["rows"] == expected


def test_cropped_art_needs_credit(topic):
    timeline = Timeline.from_file(FIXTURES / "timeline.json")
    visual = timeline.scenes[2].visuals[0]
    asset = timeline.assets[visual.asset_id]
    asset.metadata["image_kind"] = "png"
    prepare_timeline(timeline, topic, None)

    for kind in ("art_crop", "art"):
        asset.metadata["image_kind"] = kind
        for missing in (None, "", "  "):
            visual.credit = missing
            with pytest.raises(ContractError, match="artist"):
                prepare_timeline(timeline, topic, None)
        visual.credit = asset.credit
        prepare_timeline(timeline, topic, None)

        asset.license = None
        with pytest.raises(ContractError, match="copyright"):
            prepare_timeline(timeline, topic, None)
        asset.license = "© Wizards of the Coast LLC"
        prepare_timeline(timeline, topic, None)
