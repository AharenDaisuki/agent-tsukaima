import json
from datetime import date

import pytest
from pydantic import ValidationError

from tsukaima.analysis import Analysis
from tsukaima.base import ContractError
from tsukaima.bindings import build_candidates
from tsukaima.checks import run_checks
from tsukaima.markers import EntityRef
from tsukaima.mcp_servers import McpServerSpec, resolve_mcp_servers
from tsukaima.paths import find_mcp_servers_dir
from tsukaima.render import prepare_timeline
from tsukaima.sources import (
    AssetSourceSpec,
    DataSourceSpec,
    DateWindow,
    collect_snapshots,
    resolve_assets,
)
from tsukaima.templates import VisualRule
from tsukaima.timeline import Timeline

WINDOW = DateWindow(start=date(2027, 1, 1), end=date(2027, 1, 7))
ALPHA = EntityRef(kind="SUBJECT", name="Alpha")


def assets(prefix, count=1, kinds=()):
    return AssetSourceSpec(
        entry="sources.fake:FakeAssets", config={"prefix": prefix, "count": count}, kinds=kinds
    )


def plug(topic, result):
    """Install a function in the topic that returns `result`."""
    (topic.directory / "custom.py").write_text(f"def run(ctx):\n    return {result!r}\n")
    return "custom:run"


def test_collect_snapshots(topic, caplog):
    data = topic.sources.data
    data["other"] = DataSourceSpec(entry="sources.fake:FakeData", config={"label": "other"})
    data["down"] = DataSourceSpec(entry="sources.fake:BrokenData", optional=True)
    snapshots = collect_snapshots(topic, WINDOW)
    assert {k: s.source for k, s in snapshots.items()} == {
        "main": "source-fake",
        "other": "source-other",
    }
    assert "down" in caplog.text

    data["down"].optional = False
    with pytest.raises(OSError, match="offline"):
        collect_snapshots(topic, WINDOW)
    data.clear()
    with pytest.raises(ContractError, match="declares no data source"):
        collect_snapshots(topic, WINDOW)


def test_resolve_assets_joins_sources(topic):
    topic.sources.assets["more"] = assets("more")
    group = EntityRef(kind="GROUP", name="Team")
    [resolved] = resolve_assets(topic, [ALPHA, group, ALPHA])
    assert resolved.need == "required"
    assert [a.asset_id for a in resolved.candidates] == [
        "img-alpha-0",
        "img-alpha-1",
        "more-alpha-0",
    ]

    topic.sources.assets["copy"] = assets("img")
    with pytest.raises(ContractError, match="duplicate asset id"):
        resolve_assets(topic, [ALPHA])


def test_resolve_assets_routes_by_kind(topic):
    topic.script_style.markers["GROUP"].asset = "optional"
    topic.sources.assets["logos"] = assets("logo", kinds=["GROUP"])
    subject, group = resolve_assets(topic, [ALPHA, EntityRef(kind="GROUP", name="Team")])
    assert len(subject.candidates) == 2
    assert [a.asset_id for a in group.candidates] == ["logo-team-0"]


def test_missing_assets(topic):
    topic.sources.assets["images"] = assets("img", count=0)
    with pytest.raises(ContractError, match="no asset found"):
        resolve_assets(topic, [ALPHA])
    topic.script_style.markers["SUBJECT"].asset = "optional"
    assert resolve_assets(topic, [ALPHA])[0].candidates == []


def test_mcp_servers(topic, root, tmp_path, monkeypatch):
    assert find_mcp_servers_dir() == root / "packages" / "mcp-servers"
    shared = tmp_path / "servers"
    monkeypatch.setenv("TSUKAIMA_MCP_SERVERS_DIR", str(shared))
    topic.mcp_servers["feed"] = McpServerSpec(server="feed-mcp", config={"region": "north"})
    with pytest.raises(ContractError, match="not found"):
        resolve_mcp_servers(topic)

    for parent, command in ((shared, "shared"), (topic.directory / "mcp", "local")):
        (parent / "feed-mcp").mkdir(parents=True)
        manifest = {"schema_version": 1, "command": command, "args": ["serve"]}
        (parent / "feed-mcp" / "server.json").write_text(json.dumps(manifest))
        server = resolve_mcp_servers(topic)["feed"]
        assert server.command == command and server.args == ["serve"]
        assert server.cwd == (parent / "feed-mcp").resolve()
        assert server.config == {"region": "north"}


def test_build_candidates(topic, analysis_data):
    analysis = Analysis.model_validate(analysis_data)
    bars, pair = build_candidates(topic, analysis)
    assert (bars.segment, bars.template, bars.id) == ("ranking", "bars", "top")
    assert bars.visuals[0].to_visual().data == {"values": [3, 2]}
    assert analysis.fields["ranking"] == [3, 2, 1]
    assert pair.visuals[0].to_visual("dot").asset_id == "dot"


def candidate(*visuals, id="one"):
    return {"id": id, "visuals": list(visuals)}


GOOD = {"kind": "chart", "data": {"values": [1]}}


@pytest.mark.parametrize(
    ("result", "message"),
    [
        ("nope", "invalid result"),
        ([candidate(GOOD), candidate(GOOD)], "duplicate candidate id"),
        ([candidate({"kind": "x"})], "unknown visual kind"),
        ([candidate({"kind": "chart"})], "needs data"),
        ([candidate({"kind": "chart", "data": {"values": "many"}})], r"\$\.values"),
        ([candidate({"kind": "text"})], "needs a chart visual"),
        ([candidate(GOOD, {"kind": "portrait"})], "needs an entity"),
        (
            [candidate(GOOD, {"kind": "portrait", "entity": {"kind": "SUBJECT", "name": "B"}})],
            "unknown entity",
        ),
        (
            [candidate(GOOD, {"kind": "portrait", "entity": {"kind": "GROUP", "name": "G"}})],
            "has no assets",
        ),
    ],
)
def test_build_candidates_rejects_bad_output(topic, analysis_data, result, message):
    analysis_data["entities"].append({"id": "g", "kind": "GROUP", "name": "G"})
    topic.episode.segments[0].bindings["bars"] = plug(topic, result)
    with pytest.raises(ContractError, match=message):
        build_candidates(topic, Analysis.model_validate(analysis_data))


def test_failing_binding(topic, analysis_data):
    topic.episode.segments[0].bindings["bars"] = "hooks:never"
    with pytest.raises(ContractError, match="hooks:never failed"):
        build_candidates(topic, Analysis.model_validate(analysis_data))


def test_visual_rules(topic, media, timeline_data):
    schema = {"properties": {"asset": {"properties": {"credit": {"type": "string"}}}}}
    rule = VisualRule.model_validate({"description": "Credit needed.", "schema": schema})
    assert rule.model_dump()["schema"] == schema
    topic.scene_templates.get("pair").visuals[0].rules.append(rule)
    prepare_timeline(Timeline.model_validate(timeline_data), topic, media)

    timeline_data["assets"]["host"]["credit"] = None
    with pytest.raises(ContractError, match="Credit needed"):
        prepare_timeline(Timeline.model_validate(timeline_data), topic, media)
    with pytest.raises(ValidationError, match="invalid rule schema"):
        VisualRule(description="Bad.", schema={"type": 3})


def test_run_checks(topic, media, timeline_data, analysis_data):
    timeline = Timeline.model_validate(timeline_data)
    assert run_checks(topic, timeline) == []
    [issue] = run_checks(topic, timeline, Analysis.model_validate(analysis_data))
    assert (issue.check, issue.severity, issue.scene) == ("narration", "warning", "intro")

    topic.checks["narration"] = plug(topic, [{"message": "Bad.", "scene": "missing"}])
    with pytest.raises(ContractError, match="unknown scene"):
        run_checks(topic, timeline)

    topic.checks["narration"] = "absent:run"
    prepare_timeline(timeline, topic, media)
    with pytest.raises(ContractError, match="cannot load"):
        run_checks(topic, timeline)
