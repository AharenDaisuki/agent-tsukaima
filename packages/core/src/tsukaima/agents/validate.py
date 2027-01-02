"""Static checks for a planned Timeline, before TTS or rendering."""

from tsukaima.analysis import Analysis
from tsukaima.base import ContractError
from tsukaima.markers import locate_markers
from tsukaima.timeline import Timeline
from tsukaima.topic import Topic


def validate_plan(timeline: Timeline, topic: Topic, analysis: Analysis) -> None:
    """Check that a planned Timeline can be spoken and rendered later."""
    if timeline.topic_id != topic.id:
        raise ContractError(f"timeline is for {timeline.topic_id!r}, expected {topic.id!r}")
    analysis.validate_for(topic)
    missing = topic.episode.missing_segments(
        (scene.segment for scene in timeline.scenes), analysis.fields
    )
    if missing:
        raise ContractError(f"timeline is missing required segments: {', '.join(missing)}")
    missing_templates = []
    for segment in topic.episode.active_segments(analysis.fields):
        used = {scene.template for scene in timeline.scenes if scene.segment == segment.id}
        missing_templates.extend(
            f"{segment.id}/{template}"
            for template in segment.required_templates
            if template not in used
        )
    if missing_templates:
        raise ContractError(
            f"timeline is missing required templates: {', '.join(missing_templates)}"
        )

    speech = topic.resolved_speech()
    speakers = speech.speakers
    known_assets = set(timeline.assets)
    for scene in timeline.scenes:
        if scene.segment is not None and scene.segment not in {
            item.id for item in topic.episode.segments
        }:
            raise ContractError(f"scene {scene.id} uses unknown segment {scene.segment}")
        if not topic.has_transition(scene.transition):
            raise ContractError(f"scene {scene.id} uses unknown transition {scene.transition}")
        template = topic.scene_templates.get(scene.template)
        if template is None:
            raise ContractError(f"scene {scene.id} uses unknown template {scene.template}")
        if not template.implemented:
            raise ContractError(f"template {template.id} is not implemented yet")
        if scene.segment is not None:
            segment = next(item for item in topic.episode.segments if item.id == scene.segment)
            if scene.template not in segment.templates:
                raise ContractError(
                    f"scene {scene.id} uses template {scene.template} outside segment {segment.id}"
                )
        speaker_id = scene.speaker or speech.default_speaker
        speaker = speakers.get(speaker_id)
        if scene.delivery is not None:
            if speaker is None or scene.delivery not in speaker.styles:
                raise ContractError(
                    f"scene {scene.id} uses unknown delivery {scene.delivery!r} "
                    f"for speaker {speaker_id}"
                )
        for visual in scene.visuals:
            base = topic.base_kind(visual.kind)
            if base is None:
                raise ContractError(f"scene {scene.id} uses unknown visual kind {visual.kind}")
            if error := visual.content_error(base):
                raise ContractError(f"scene {scene.id}: {error}")
            if visual.asset_id is not None and visual.asset_id not in known_assets:
                raise ContractError(f"scene {scene.id} uses unknown asset {visual.asset_id}")
        template.check_scene(scene, timeline.assets)
        template.check_cues(scene)
        if scene.narration and topic.script_style.markers:
            locate_markers(scene.narration, topic.script_style.markers)
