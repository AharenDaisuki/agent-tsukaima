"""Run Analyst, Scriptwriter, and Director, then write the planning artifacts."""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from tsukaima.agents.models import AnalystDraft, DirectorDraft, ScriptDraft
from tsukaima.agents.validate import validate_plan
from tsukaima.analysis import Analysis
from tsukaima.base import SCHEMA_VERSION, ContractError, read_json
from tsukaima.bindings import BoundCandidate, build_candidates
from tsukaima.llm import ChatModel, load_chat_model
from tsukaima.markers import locate_markers
from tsukaima.paths import default_output_dir, find_render_dir, find_topics_dir
from tsukaima.sources import DateWindow, WeeklySnapshot, collect_snapshots, resolve_assets
from tsukaima.templates import discover_templates
from tsukaima.timeline import Asset, Cue, Scene, Timeline, Visual
from tsukaima.topic import Topic, load_topic

logger = logging.getLogger(__name__)

MAX_NODE_RETRIES = 2
MAX_NODE_ATTEMPTS = MAX_NODE_RETRIES + 1
WORDS_PER_MINUTE = 150
SECONDS_PER_MINUTE = 60
SNAPSHOT_NAME = "01-meta-snapshot.json"
ANALYSIS_NAME = "02-analysis.json"
SCRIPT_NAME = "03-script.md"
TIMELINE_NAME = "04-timeline.json"
MEMORY_FILE = "memory/episodes.jsonl"
INTRO_TEMPLATES = ("title",)
OUTRO_TEMPLATES = ("closing",)


class PlanState(TypedDict, total=False):
    snapshot: dict[str, Any]
    analysis: dict[str, Any]
    script: str
    timeline: dict[str, Any]


def plan_episode(
    topic_id: str,
    week: str,
    out: Path,
    *,
    snapshot_path: Path | None = None,
    topics_dir: Path | None = None,
    assets_dir: Path | None = None,
    model: ChatModel | None = None,
) -> Path:
    """Plan one episode and write snapshot, analysis, script, and Timeline."""
    topics = find_topics_dir(topics_dir)
    if topics is None:
        raise ContractError("cannot find a topics directory; pass --topics-dir")
    render_dir = find_render_dir()
    builtin = discover_templates(render_dir / "templates") if render_dir else None
    topic = load_topic(topics, topic_id, builtin)
    chat = model or load_chat_model()
    snapshot = _load_snapshot(topic, week, snapshot_path)
    out.mkdir(parents=True, exist_ok=True)
    _write_json(out / SNAPSHOT_NAME, snapshot)

    graph = _graph(topic, week, chat, assets_dir)
    state = graph.invoke({"snapshot": snapshot})
    analysis = Analysis.model_validate(state["analysis"])
    timeline = Timeline.model_validate(state["timeline"])
    validate_plan(timeline, topic, analysis)

    _write_json(out / ANALYSIS_NAME, analysis.model_dump(mode="json"))
    (out / SCRIPT_NAME).write_text(state["script"].rstrip() + "\n", encoding="utf-8")
    _write_json(out / TIMELINE_NAME, timeline.model_dump(mode="json"))
    return out / TIMELINE_NAME


def plan_fixture_dir(topic_id: str, week: str) -> Path:
    return default_output_dir() / topic_id / week


def _graph(topic: Topic, week: str, model: ChatModel, assets_dir: Path | None):
    prepared: dict[str, Any] = {}

    def analyst(state: PlanState) -> PlanState:
        analysis, assets, resolved = _run_analyst(topic, week, state["snapshot"], model, assets_dir)
        prepared["assets"] = assets
        prepared["resolved"] = resolved
        return {"analysis": analysis.model_dump(mode="json")}

    def scriptwriter(state: PlanState) -> PlanState:
        analysis = Analysis.model_validate(state["analysis"])
        script = _run_scriptwriter(topic, analysis, model)
        return {"script": script}

    def director(state: PlanState) -> PlanState:
        analysis = Analysis.model_validate(state["analysis"])
        timeline = _run_director(
            topic,
            week,
            analysis,
            state["script"],
            model,
            assets_dir,
            assets=prepared.get("assets"),
            resolved=prepared.get("resolved"),
        )
        return {"timeline": timeline.model_dump(mode="json")}

    builder = StateGraph(PlanState)
    builder.add_node("analyst", analyst)
    builder.add_node("scriptwriter", scriptwriter)
    builder.add_node("director", director)
    builder.add_edge(START, "analyst")
    builder.add_edge("analyst", "scriptwriter")
    builder.add_edge("scriptwriter", "director")
    builder.add_edge("director", END)
    return builder.compile()


def _run_analyst(
    topic: Topic,
    week: str,
    snapshot: dict[str, Any],
    model: ChatModel,
    assets_dir: Path | None,
) -> tuple[Analysis, dict[str, Asset], dict[tuple[str, str], str]]:
    prompt = topic.prompts.analyst
    user = _join(
        f"Week: {week}",
        f"Language: {topic.language}",
        "Write analysis JSON with summary, entities, and fields.",
        "Cover every required analysis field. Keep entity names in the source language.",
        "If several data sources are present, choose one and say so in the summary.",
        f"Analysis schema:\n{json.dumps(topic.analysis_schema, ensure_ascii=False)}",
        f"Required segments:\n{_segment_brief(topic)}",
        f"Snapshot:\n{json.dumps(snapshot, ensure_ascii=False)}",
        _examples(prompt.examples),
    )
    last_error = "analyst failed"
    for attempt in range(MAX_NODE_ATTEMPTS):
        try:
            draft = model.complete(
                system=prompt.system or _default_system("analyst", topic),
                user=user if attempt == 0 else f"{user}\nPrevious error: {last_error}",
                schema=AnalystDraft,
            )
            analysis = Analysis(
                schema_version=SCHEMA_VERSION,
                topic_id=topic.id,
                week=week,
                language=topic.language,
                summary=draft.summary,
                entities=draft.entities,
                fields=draft.fields,
            )
            analysis.validate_for(topic)
            assets, resolved = _preflight_analysis(topic, analysis, assets_dir)
            return analysis, assets, resolved
        except (ContractError, ValueError) as exc:
            last_error = str(exc)
            logger.warning("analyst attempt %s failed: %s", attempt + 1, last_error)
    raise ContractError(f"analyst failed after {MAX_NODE_ATTEMPTS} attempts: {last_error}")


def _run_scriptwriter(topic: Topic, analysis: Analysis, model: ChatModel) -> str:
    prompt = topic.prompts.scriptwriter
    memory = _last_memory(topic)
    low, high = topic.episode.target_duration_sec.min, topic.episode.target_duration_sec.max
    required = ", ".join(
        f"{segment.id} ({segment.name})" for segment in topic.episode.required_segments
    )
    user = _join(
        f"Language: {topic.language}",
        f"Tone: {topic.script_style.tone}",
        f"Banned words: {', '.join(topic.script_style.banned_words) or 'none'}",
        f"Target spoken length: {low:.0f}-{high:.0f} seconds.",
        f"Required segments, in order: {required}.",
        "Write one section per required segment, in that order. "
        "Start each section with the segment id on its own line. Insert entity markers.",
        f"Marker kinds: {', '.join(topic.script_style.markers)}",
        "Use only those marker kinds. Do not invent kinds such as SEGMENT.",
        "A marker whose target is an analysis field must use the field name exactly: "
        + ", ".join(analysis.fields),
        f"Analysis:\n{analysis.model_dump_json()}",
        f"Last episode memory:\n{memory}" if memory else "Last episode memory: none",
        _examples(prompt.examples),
    )
    last_error = "scriptwriter failed"
    for attempt in range(MAX_NODE_ATTEMPTS):
        try:
            draft = model.complete(
                system=prompt.system or _default_system("scriptwriter", topic),
                user=user if attempt == 0 else f"{user}\nPrevious error: {last_error}",
                schema=ScriptDraft,
            )
            analysis.check_markers(draft.text, topic)
            _check_banned(draft.text, topic)
            _check_script_length(draft.text, topic)
            _check_segment_coverage(draft.text, topic)
            return draft.text
        except (ContractError, ValueError) as exc:
            last_error = str(exc)
            logger.warning("scriptwriter attempt %s failed: %s", attempt + 1, last_error)
    raise ContractError(f"scriptwriter failed after {MAX_NODE_ATTEMPTS} attempts: {last_error}")


def _preflight_analysis(
    topic: Topic, analysis: Analysis, assets_dir: Path | None
) -> tuple[dict[str, Asset], dict[tuple[str, str], str]]:
    """Reject an analysis that cannot bind visuals or resolve required assets."""
    build_candidates(topic, analysis)
    return _resolve_scene_assets(topic, analysis, assets_dir)


def _run_director(
    topic: Topic,
    week: str,
    analysis: Analysis,
    script: str,
    model: ChatModel,
    assets_dir: Path | None,
    *,
    assets: dict[str, Asset] | None = None,
    resolved: dict[tuple[str, str], str] | None = None,
) -> Timeline:
    candidates = build_candidates(topic, analysis)
    if assets is None or resolved is None:
        assets, resolved = _resolve_scene_assets(topic, analysis, assets_dir)
    prompt = topic.prompts.director
    styles = _declared_styles(topic)
    user = _join(
        f"Episode: {week}",
        "Split the script into scenes. Cover every required segment.",
        "Use every required template listed for a segment.",
        "Use only listed templates and candidate ids. Do not invent assets.",
        f"Required segments:\n{_segment_brief(topic)}",
        "Keep the original markers in each scene narration.",
        "Use only declared marker kinds.",
        f"Declared delivery styles: {', '.join(styles) or 'none'}",
        f"Templates:\n{_template_brief(topic)}",
        f"Candidates:\n{_candidate_brief(candidates)}",
        f"Entities:\n{json.dumps([e.model_dump() for e in analysis.entities], ensure_ascii=False)}",
        f"Script:\n{script}",
        _examples(prompt.examples),
    )
    last_error = "director failed"
    for attempt in range(MAX_NODE_ATTEMPTS):
        try:
            draft = model.complete(
                system=prompt.system or _default_system("director", topic),
                user=user if attempt == 0 else f"{user}\nPrevious error: {last_error}",
                schema=DirectorDraft,
            )
            timeline = _assemble_timeline(
                topic, week, analysis, draft, candidates, assets, resolved
            )
            validate_plan(timeline, topic, analysis)
            return timeline
        except (ContractError, ValueError) as exc:
            last_error = str(exc)
            logger.warning("director attempt %s failed: %s", attempt + 1, last_error)
    raise ContractError(f"director failed after {MAX_NODE_ATTEMPTS} attempts: {last_error}")


def _assemble_timeline(
    topic: Topic,
    week: str,
    analysis: Analysis,
    draft: DirectorDraft,
    candidates: list[BoundCandidate],
    assets: dict[str, Asset],
    resolved: dict[tuple[str, str], str],
) -> Timeline:
    by_key = {(item.segment, item.template, item.id): item for item in candidates}
    scenes = []
    for plan in draft.scenes:
        _check_delivery(topic, plan.delivery, plan.id)
        visuals = _scene_visuals(topic, plan, by_key, resolved)
        template = topic.scene_templates.get(plan.template)
        narration, cues = _spoken_cues(
            topic, analysis, plan.narration, plan.cues, template.actions if template else []
        )
        scenes.append(
            Scene(
                id=plan.id,
                segment=plan.segment,
                narration=narration,
                template=plan.template,
                visuals=visuals,
                bgm_mood=plan.bgm_mood,
                transition=plan.transition,
                delivery=plan.delivery,
                cues=cues,
            )
        )
    return Timeline(
        schema_version=SCHEMA_VERSION,
        topic_id=topic.id,
        episode_id=week.lower(),
        target_duration_sec=topic.episode.target_duration_sec,
        assets=assets,
        scenes=scenes,
    )


def _scene_visuals(
    topic: Topic,
    plan,
    candidates: dict[tuple[str, str, str], BoundCandidate],
    resolved: dict[tuple[str, str], str],
) -> list[Visual]:
    if plan.segment is None:
        caption = plan.caption or plan.narration or topic.name
        return [Visual(kind="text", caption=caption)]
    if plan.candidate_id is None:
        matching = [
            item
            for (segment, template, _), item in candidates.items()
            if segment == plan.segment and template == plan.template
        ]
        if len(matching) != 1:
            raise ContractError(
                f"scene {plan.id} needs a candidate_id for {plan.segment}/{plan.template}"
            )
        candidate = matching[0]
    else:
        candidate = candidates.get((plan.segment, plan.template, plan.candidate_id))
        if candidate is None:
            raise ContractError(
                f"scene {plan.id} uses unknown candidate {plan.candidate_id} "
                f"for {plan.segment}/{plan.template}"
            )
    visuals = []
    for draft in candidate.visuals:
        asset_id = None
        credit = draft.credit
        if draft.entity is not None:
            asset_id = resolved.get((draft.entity.kind, draft.entity.name))
            if asset_id is None and topic.base_kind(draft.kind) == "image":
                raise ContractError(
                    f"scene {plan.id} has no asset for [{draft.entity.kind}: {draft.entity.name}]"
                )
        visuals.append(draft.to_visual(asset_id).model_copy(update={"credit": credit}))
    return visuals


def _resolve_scene_assets(
    topic: Topic, analysis: Analysis, assets_dir: Path | None
) -> tuple[dict[str, Asset], dict[tuple[str, str], str]]:
    del assets_dir  # Sources read TSUKAIMA_ASSETS_DIR or the checkout assets link.
    resolved_list = resolve_assets(topic, analysis.entities)
    assets: dict[str, Asset] = {}
    chosen: dict[tuple[str, str], str] = {}
    for item in resolved_list:
        if not item.candidates:
            continue
        best = item.candidates[0]
        path, scope = _asset_location(best.path)
        assets[best.asset_id] = Asset(
            path=path,
            media_type=best.media_type,
            source_url=best.source_url,
            credit=best.credit,
            license=best.license,
            metadata=best.metadata,
            scope=scope,
        )
        chosen[(item.entity.kind, item.entity.name)] = best.asset_id
        for entity in analysis.entities:
            if entity.kind == item.entity.kind and entity.name == item.entity.name:
                chosen[(entity.kind, entity.name)] = best.asset_id
    return assets, chosen


def _asset_location(path: Path) -> tuple[str, str]:
    parts = path.parts
    if "shared" in parts:
        index = parts.index("shared")
        return "/".join(parts[index + 1 :]), "shared"
    if "episodes" in parts:
        index = parts.index("episodes")
        rest = parts[index + 2 :] if len(parts) > index + 2 else parts[index + 1 :]
        return "/".join(rest) if rest else path.name, "episode"
    return path.name, "episode"


def _spoken_cues(
    topic: Topic,
    analysis: Analysis,
    narration: str,
    given: list[Cue],
    actions: list[str],
) -> tuple[str, list[Cue]]:
    if not narration or not topic.script_style.markers or "[" not in narration:
        return narration, given
    spoken, hits = locate_markers(narration, topic.script_style.markers)
    if "highlight" not in actions:
        return spoken, []
    ids = {(entity.kind, entity.name): entity.id for entity in analysis.entities}
    cues = []
    for hit in hits:
        target = ids.get((hit.kind, hit.name))
        if target is None and hit.name in analysis.fields:
            target = hit.name
        if target is None:
            continue
        cues.append(Cue(action="highlight", target=target, char_offset=hit.char_offset))
    cues.sort(key=lambda cue: cue.char_offset)
    return spoken, cues


def _check_delivery(topic: Topic, delivery: str | None, scene_id: str) -> None:
    if delivery is None:
        return
    styles = set(_declared_styles(topic))
    if delivery not in styles:
        raise ContractError(f"scene {scene_id} uses unknown delivery {delivery!r}")


def _declared_styles(topic: Topic) -> list[str]:
    styles: list[str] = []
    for speaker in topic.resolved_speech().speakers.values():
        styles.extend(speaker.styles)
    return styles


def _load_snapshot(topic: Topic, week: str, snapshot_path: Path | None) -> dict[str, Any]:
    if snapshot_path is not None:
        data = read_json(snapshot_path)
        if not isinstance(data, dict):
            raise ContractError(f"{snapshot_path} must contain a JSON object")
        return data
    window = _week_window(week)
    snapshots = collect_snapshots(topic, window)
    return {
        name: snapshot.model_dump(mode="json") if isinstance(snapshot, WeeklySnapshot) else snapshot
        for name, snapshot in snapshots.items()
    }


def _week_window(week: str) -> DateWindow:
    year_text, week_text = week.split("-W")
    start = date.fromisocalendar(int(year_text), int(week_text), 1)
    return DateWindow(start=start, end=start + timedelta(days=6))


def _last_memory(topic: Topic) -> str | None:
    path = topic.directory / MEMORY_FILE
    if not path.is_file():
        return None
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return lines[-1] if lines else None


def _check_banned(script: str, topic: Topic) -> None:
    lowered = script.lower()
    for word in topic.script_style.banned_words:
        if word.lower() in lowered:
            raise ContractError(f"script uses banned word {word!r}")


def _check_script_length(script: str, topic: Topic) -> None:
    words = [part for part in script.replace("\n", " ").split(" ") if part]
    seconds = len(words) / WORDS_PER_MINUTE * SECONDS_PER_MINUTE
    target = topic.episode.target_duration_sec
    if seconds < target.min or seconds > target.max:
        raise ContractError(
            f"script is about {seconds:.0f}s; target is {target.min:.0f}-{target.max:.0f}s"
        )


def _check_segment_coverage(script: str, topic: Topic) -> None:
    lowered = script.lower()
    missing = [
        segment.id
        for segment in topic.episode.required_segments
        if segment.id not in lowered and segment.name.lower() not in lowered
    ]
    if missing:
        raise ContractError(f"script is missing segments: {', '.join(missing)}")


def _segment_brief(topic: Topic) -> str:
    rows = []
    for segment in topic.episode.segments:
        rows.append(
            {
                "id": segment.id,
                "name": segment.name,
                "required": segment.required,
                "fields": segment.analysis_fields,
                "templates": segment.templates,
                "required_templates": segment.required_templates,
            }
        )
    return json.dumps(rows, ensure_ascii=False)


def _template_brief(topic: Topic) -> str:
    rows = []
    for template in topic.scene_templates.templates:
        if not template.implemented:
            continue
        rows.append(
            {
                "id": template.id,
                "description": template.description,
                "actions": template.actions,
            }
        )
    return json.dumps(rows, ensure_ascii=False)


def _candidate_brief(candidates: list[BoundCandidate]) -> str:
    rows = [
        {"segment": item.segment, "template": item.template, "id": item.id} for item in candidates
    ]
    return json.dumps(rows, ensure_ascii=False)


def _default_system(role: str, topic: Topic) -> str:
    return (
        f"You are the {role} for topic {topic.id}. Reply with JSON only. Write in {topic.language}."
    )


def _examples(examples: list[str]) -> str:
    if not examples:
        return ""
    return "Examples:\n" + "\n\n".join(examples)


def _join(*parts: str) -> str:
    return "\n\n".join(part for part in parts if part)


def _write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
