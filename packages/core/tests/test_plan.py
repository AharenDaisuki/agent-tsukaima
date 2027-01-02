import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from tsukaima.agents import pipeline
from tsukaima.agents.models import AnalystDraft, DirectorDraft, ScenePlan, ScriptDraft
from tsukaima.agents.pipeline import plan_episode
from tsukaima.agents.validate import validate_plan
from tsukaima.analysis import Analysis
from tsukaima.base import ContractError
from tsukaima.markers import locate_markers
from tsukaima.templates import discover_templates
from tsukaima.timeline import Cue, Timeline
from tsukaima.topic import load_topic

ROOT = Path(__file__).resolve().parents[3]
RENDER = ROOT / "packages" / "render"
WEEK = "2027-W01"
SCRIPT_WORDS = 160


def _script() -> str:
    filler = " ".join(["alpha"] * SCRIPT_WORDS)
    return f"Ranking and Highlight this week. [FIGURE: ranking] [SUBJECT: Alpha] leads. {filler}"


STALE_CUE_OFFSET = 99
RANK_NARRATION = "[FIGURE: ranking] Ranking holds."


class FakeModel:
    def __init__(
        self,
        fail_first: bool = False,
        stale_cues: bool = False,
        entities: list[dict] | None = None,
    ):
        self.fail_first = fail_first
        self.stale_cues = stale_cues
        self.entities = (
            entities
            if entities is not None
            else [{"id": "alpha", "kind": "SUBJECT", "name": "Alpha"}]
        )
        self.calls = 0
        self.script_calls = 0

    def complete(self, *, system: str, user: str, schema: type[BaseModel]):
        self.calls += 1
        if schema is AnalystDraft:
            if self.fail_first and self.calls == 1:
                raise ContractError("bad analyst json")
            return AnalystDraft(
                summary="Alpha leads the ranking.",
                entities=self.entities,
                fields={"ranking": [3, 2, 1], "highlights": ["Alpha"]},
            )
        if schema is ScriptDraft:
            self.script_calls += 1
            return ScriptDraft(text=_script())
        if schema is DirectorDraft:
            return DirectorDraft(
                scenes=[
                    ScenePlan(id="intro", template="title", caption="Example", narration="Hello."),
                    ScenePlan(
                        id="rank",
                        segment="ranking",
                        template="bars",
                        candidate_id="top",
                        narration=RANK_NARRATION if self.stale_cues else "Ranking holds.",
                        cues=(
                            [
                                Cue(
                                    action="highlight",
                                    target="ranking",
                                    char_offset=STALE_CUE_OFFSET,
                                )
                            ]
                            if self.stale_cues
                            else []
                        ),
                    ),
                    ScenePlan(
                        id="pair",
                        segment="highlight",
                        template="pair",
                        candidate_id="alpha",
                        narration="[SUBJECT: Alpha] is the highlight.",
                    ),
                    ScenePlan(id="outro", template="closing", caption="Done", narration="Bye."),
                ]
            )
        raise AssertionError(schema)


@pytest.fixture
def snapshot(tmp_path):
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps({"main": {"source": "fake", "data": {}}}), encoding="utf-8")
    return path


def test_plan_episode_offline(topics_dir, assets_dir, snapshot, tmp_path):
    out = tmp_path / "out"
    timeline_path = plan_episode(
        "test-topic",
        WEEK,
        out,
        snapshot_path=snapshot,
        topics_dir=topics_dir,
        assets_dir=assets_dir,
        model=FakeModel(),
    )
    timeline = Timeline.from_file(timeline_path)
    analysis = Analysis.from_file(out / "02-analysis.json")
    topic = load_topic(topics_dir, "test-topic", discover_templates(RENDER / "templates"))
    validate_plan(timeline, topic, analysis)
    assert {scene.segment for scene in timeline.scenes if scene.segment} == {"ranking", "highlight"}
    pair = next(scene for scene in timeline.scenes if scene.id == "pair")
    assert "[" not in pair.narration
    assert (out / "03-script.md").is_file()


def test_analyst_retries_then_succeeds(topics_dir, assets_dir, snapshot, tmp_path):
    model = FakeModel(fail_first=True)
    plan_episode(
        "test-topic",
        WEEK,
        tmp_path / "retry",
        snapshot_path=snapshot,
        topics_dir=topics_dir,
        assets_dir=assets_dir,
        model=model,
    )
    assert model.calls >= 4


def test_analyst_retries_when_candidates_fail(
    topics_dir, assets_dir, snapshot, tmp_path, monkeypatch
):
    calls = {"count": 0}
    real = pipeline.build_candidates

    def flaky(topic, analysis):
        calls["count"] += 1
        if calls["count"] == 1:
            raise ContractError("bad candidates")
        return real(topic, analysis)

    monkeypatch.setattr(pipeline, "build_candidates", flaky)
    plan_episode(
        "test-topic",
        WEEK,
        tmp_path / "candidate-retry",
        snapshot_path=snapshot,
        topics_dir=topics_dir,
        assets_dir=assets_dir,
        model=FakeModel(),
    )
    assert calls["count"] >= 2


def test_stale_director_cues_are_rebuilt_from_spoken_text(
    topics_dir, assets_dir, snapshot, tmp_path
):
    out = tmp_path / "stale"
    timeline = Timeline.from_file(
        plan_episode(
            "test-topic",
            WEEK,
            out,
            snapshot_path=snapshot,
            topics_dir=topics_dir,
            assets_dir=assets_dir,
            model=FakeModel(stale_cues=True),
        )
    )
    topic = load_topic(topics_dir, "test-topic", discover_templates(RENDER / "templates"))
    rank = next(scene for scene in timeline.scenes if scene.id == "rank")
    spoken, hits = locate_markers(RANK_NARRATION, topic.script_style.markers)
    assert rank.narration == spoken
    assert "[" not in rank.narration
    assert rank.cues
    assert [cue.char_offset for cue in rank.cues] == [hit.char_offset for hit in hits]
    assert all(cue.char_offset <= len(rank.narration) for cue in rank.cues)
    assert STALE_CUE_OFFSET not in {cue.char_offset for cue in rank.cues}


def _plan(topics_dir, assets_dir, snapshot, tmp_path, model):
    return plan_episode(
        "test-topic",
        WEEK,
        tmp_path / "preflight",
        snapshot_path=snapshot,
        topics_dir=topics_dir,
        assets_dir=assets_dir,
        model=model,
    )


def test_missing_visual_entity_stops_before_scriptwriter(
    topics_dir, assets_dir, snapshot, tmp_path
):
    model = FakeModel(entities=[])
    with pytest.raises(ContractError, match="analyst failed"):
        _plan(topics_dir, assets_dir, snapshot, tmp_path, model)
    assert model.script_calls == 0
    assert model.calls == 3


def test_duplicate_entity_names_stop_before_scriptwriter(
    topics_dir, assets_dir, snapshot, tmp_path
):
    model = FakeModel(
        entities=[
            {"id": "alpha", "kind": "SUBJECT", "name": "Alpha"},
            {"id": "alpha-2", "kind": "SUBJECT", "name": "Alpha"},
        ]
    )
    with pytest.raises(ContractError, match="analyst failed"):
        _plan(topics_dir, assets_dir, snapshot, tmp_path, model)
    assert model.script_calls == 0
    assert model.calls == 3


def test_missing_required_asset_stops_before_scriptwriter(
    topics_dir, assets_dir, snapshot, tmp_path, monkeypatch
):
    def missing(topic, entities):
        raise ContractError("no asset found for [SUBJECT: Alpha]")

    monkeypatch.setattr(pipeline, "resolve_assets", missing)
    model = FakeModel()
    with pytest.raises(ContractError, match="analyst failed"):
        _plan(topics_dir, assets_dir, snapshot, tmp_path, model)
    assert model.script_calls == 0
    assert model.calls == 3


def test_missing_required_template_is_rejected(topics_dir, assets_dir, snapshot, tmp_path):
    out = tmp_path / "required-template"
    timeline = Timeline.from_file(
        plan_episode(
            "test-topic",
            WEEK,
            out,
            snapshot_path=snapshot,
            topics_dir=topics_dir,
            assets_dir=assets_dir,
            model=FakeModel(),
        )
    )
    analysis = Analysis.from_file(out / "02-analysis.json")
    topic = load_topic(topics_dir, "test-topic", discover_templates(RENDER / "templates"))
    ranking = next(segment for segment in topic.episode.segments if segment.id == "ranking")
    ranking.required_templates.append("pair")
    with pytest.raises(ContractError, match="missing required templates"):
        validate_plan(timeline, topic, analysis)


def test_unsupported_cue_is_rejected(topic, timeline_data, analysis_data):
    timeline_data["scenes"][1]["cues"] = [
        Cue(action="zoom", target="top", char_offset=0).model_dump()
    ]
    timeline = Timeline.model_validate(timeline_data)
    with pytest.raises(ContractError, match="does not support"):
        validate_plan(timeline, topic, Analysis.model_validate(analysis_data))
