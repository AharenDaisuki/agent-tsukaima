import os
from pathlib import Path

import pytest

from tsukaima.agents.pipeline import plan_episode
from tsukaima.agents.validate import validate_plan
from tsukaima.analysis import Analysis
from tsukaima.env import load_env
from tsukaima.templates import discover_templates
from tsukaima.timeline import Timeline
from tsukaima.topic import load_topic

ROOT = Path(__file__).resolve().parents[3]
SNAPSHOT = ROOT / "fixtures" / "mtg-weekly" / "episodes" / "sample" / "snapshot.json"
WEEK = "2027-W01"
LIVE_RUNS = 3
REQUIRED = {"top8", "meta_share", "win_rate", "deck_iteration", "pickup_decklist", "silver_bullet"}


@pytest.mark.skipif(
    os.environ.get("TSUKAIMA_LLM_TEST") != "1",
    reason="set TSUKAIMA_LLM_TEST=1 to call the live model",
)
def test_live_plan_repeats_on_one_snapshot(tmp_path):
    load_env(ROOT)
    builtin = discover_templates(ROOT / "packages" / "render" / "templates")
    topic = load_topic(ROOT / "topics", "mtg-weekly", builtin)
    for index in range(LIVE_RUNS):
        out = tmp_path / f"run-{index}"
        timeline = Timeline.from_file(
            plan_episode(
                "mtg-weekly",
                WEEK,
                out,
                snapshot_path=SNAPSHOT,
                topics_dir=ROOT / "topics",
            )
        )
        analysis = Analysis.from_file(out / "02-analysis.json")
        validate_plan(timeline, topic, analysis)
        covered = {scene.segment for scene in timeline.scenes if scene.segment}
        assert REQUIRED <= covered
        templates = {(scene.segment, scene.template) for scene in timeline.scenes}
        assert ("meta_share", "meta_share_bars") in templates
        assert ("meta_share", "meta_share_scatter") in templates
        assert ("win_rate", "winrate_table") in templates
        assert ("win_rate", "matchup_matrix") in templates
