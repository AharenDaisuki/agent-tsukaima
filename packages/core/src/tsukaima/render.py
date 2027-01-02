"""Validate a timeline and render or preview it with Remotion."""

import os
import shutil
import signal
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from tsukaima.assets import MediaDirs, media_dirs
from tsukaima.base import Contract, ContractError
from tsukaima.paths import (
    RENDER_ENV,
    TOPICS_ENV,
    default_output_dir,
    find_render_dir,
    find_topics_dir,
)
from tsukaima.templates import discover_templates
from tsukaima.theme import Theme, load_theme
from tsukaima.timeline import Timeline, frames_for
from tsukaima.topic import Topic, load_topic
from tsukaima.tts.subtitles import fill_subtitles

COMPOSITION = "Timeline"
_EXIT_OK = 0
_SIGNAL_EXIT_OFFSET = 128
_PREVIEW_OK_RETURNCODES = frozenset(
    {
        _EXIT_OK,
        _SIGNAL_EXIT_OFFSET + signal.SIGINT,
        -signal.SIGINT,
        -signal.SIGTERM,
    }
)


class RenderError(RuntimeError):
    """The renderer is unavailable or failed."""


class RenderProps(Contract):
    """Everything the renderer receives."""

    timeline: Timeline
    theme: Theme


def _dirs(media: Path | MediaDirs) -> MediaDirs:
    return media if isinstance(media, MediaDirs) else MediaDirs(episode=media)


def prepare_timeline(
    timeline: Timeline, topic: Topic, base_dir: Path | MediaDirs | None
) -> Timeline:
    """Check that `timeline` can be rendered and fill in missing frame counts.

    Pass `base_dir=None` to skip checking that the media files exist.
    """
    if timeline.topic_id != topic.id:
        raise ContractError(f"timeline is for {timeline.topic_id!r}, expected {topic.id!r}")

    segments = {s.id for s in topic.episode.segments}
    prepared = timeline.model_copy(deep=True)
    for scene in prepared.scenes:
        if scene.segment is not None and scene.segment not in segments:
            raise ContractError(f"scene {scene.id} uses unknown segment {scene.segment}")
        if not topic.has_transition(scene.transition):
            raise ContractError(f"scene {scene.id} uses unknown transition {scene.transition}")

        template = topic.scene_templates.get(scene.template)
        if template is None:
            raise ContractError(f"scene {scene.id} uses unknown template {scene.template}")
        if not template.implemented:
            raise ContractError(f"template {template.id} is not implemented yet")

        for visual in scene.visuals:
            base = topic.base_kind(visual.kind)
            if base is None:
                raise ContractError(f"scene {scene.id} uses unknown visual kind {visual.kind}")
            if error := visual.content_error(base):
                raise ContractError(f"scene {scene.id}: {error}")
            if base == "image":
                media_type = prepared.assets[visual.asset_id].media_type
                if not media_type.startswith("image/"):
                    raise ContractError(
                        f"scene {scene.id}: asset {visual.asset_id} is {media_type}, not an image"
                    )
        template.check_scene(scene, prepared.assets)
        template.check_cues(scene)

        if scene.duration_frames is None:
            if scene.duration_ms is None:
                raise ContractError(f"scene {scene.id} has no duration")
            scene.duration_frames = frames_for(scene.duration_ms, prepared.fps)
        if not scene.subtitles:
            scene.subtitles = fill_subtitles(scene)

    if base_dir is None:
        return prepared
    dirs = _dirs(base_dir)
    for scope in ("episode", "shared"):
        paths = prepared.media_paths(scope)
        if not paths:
            continue
        directory = dirs.root(scope)
        root = directory.resolve()
        for relative in paths:
            path = (root / relative).resolve()
            if not path.is_relative_to(root):
                raise ContractError(f"media file is outside {directory}: {relative}")
            if not path.is_file():
                raise ContractError(f"media file not found: {relative} (in {directory})")
    return prepared


def load_for_render(
    fixture: Path, topics_dir: Path | None = None, assets_dir: Path | None = None
) -> tuple[RenderProps, Path, Path]:
    """Return render props, the render package, and the topics directory."""
    timeline = Timeline.from_file(fixture)
    render_dir = find_render_dir()
    if render_dir is None or not (render_dir / "package.json").is_file():
        raise RenderError(f"cannot find the render package; set {RENDER_ENV}")
    topics = find_topics_dir(topics_dir)
    if topics is None:
        raise ContractError(
            f"cannot find a topics directory; pass --topics-dir or set {TOPICS_ENV}"
        )

    topic = load_topic(topics, timeline.topic_id, discover_templates(render_dir / "templates"))
    dirs = media_dirs(timeline, fixture.resolve().parent, assets_dir)
    prepared = prepare_timeline(timeline, topic, dirs)
    theme = load_theme(render_dir / "theme.default.json", topic.directory / "theme.json")
    return RenderProps(timeline=prepared, theme=theme), render_dir, topics


def stage_media(props: RenderProps, media: Path | MediaDirs, public: Path) -> RenderProps:
    """Copy referenced media into `public` and return props that point at the copies."""
    dirs = _dirs(media)
    staged = props.model_copy(deep=True)
    episode_paths = staged.timeline.media_paths("episode")
    taken = {PurePosixPath(p).parts[0].lower() for p in episode_paths}
    prefix = "_shared"
    while prefix in taken:
        prefix = "_" + prefix

    def copy(source: Path, relative: str) -> None:
        target = public / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    for relative in episode_paths:
        copy(dirs.episode / relative, relative)
    for relative in staged.timeline.media_paths("shared"):
        copy(dirs.root("shared") / relative, f"{prefix}/{relative}")
    for asset in staged.timeline.assets.values():
        if asset.scope == "shared":
            asset.path = f"{prefix}/{asset.path}"
    return staged


@contextmanager
def _staged(
    render_dir: Path, topics: Path, props: RenderProps, base_dir: Path | MediaDirs
) -> Iterator[list[str]]:
    binary = render_dir / "node_modules" / ".bin" / "remotion"
    if not binary.exists():
        raise RenderError(f"Remotion is not installed in {render_dir}. Run pnpm install first.")
    node = shutil.which("node")
    if node is None:
        raise RenderError("Node.js is not installed.")

    env = {**os.environ, TOPICS_ENV: str(topics)}
    generate = [node, str(render_dir / "scripts" / "generate-registry.mjs")]
    if subprocess.run(generate, cwd=render_dir, env=env, check=False).returncode != 0:
        raise RenderError("could not generate the template registry")

    with tempfile.TemporaryDirectory(prefix="tsukaima-") as tmp:
        work = Path(tmp)
        # Expose only the referenced media to the renderer.
        public = work / "public"
        public.mkdir()
        staged = stage_media(props, base_dir, public)
        props_file = work / "props.json"
        props_file.write_text(staged.model_dump_json(), encoding="utf-8")
        yield [str(binary), f"--props={props_file}", f"--public-dir={public}"]


def run_remotion(
    render_dir: Path, topics: Path, props: RenderProps, base_dir: Path | MediaDirs, out: Path
) -> None:
    with _staged(render_dir, topics, props, base_dir) as (binary, *flags):
        out.parent.mkdir(parents=True, exist_ok=True)
        command = [binary, "render", COMPOSITION, str(out), *flags]
        result = subprocess.run(command, cwd=render_dir, check=False)
    if result.returncode != 0:
        raise RenderError(f"Remotion exited with status {result.returncode}")


def render_fixture(
    fixture: Path,
    out: Path | None = None,
    topics_dir: Path | None = None,
    assets_dir: Path | None = None,
) -> Path:
    props, render_dir, topics = load_for_render(fixture, topics_dir, assets_dir)
    timeline = props.timeline
    default = default_output_dir() / timeline.topic_id / f"{timeline.episode_id}.mp4"
    target = (out or default).resolve()
    if target.suffix.lower() != ".mp4":
        raise ContractError(f"output file must end in .mp4: {target}")
    dirs = media_dirs(timeline, fixture.resolve().parent, assets_dir)
    run_remotion(render_dir, topics, props, dirs, target)
    return target


def preview_fixture(
    fixture: Path, topics_dir: Path | None = None, assets_dir: Path | None = None
) -> None:
    props, render_dir, topics = load_for_render(fixture, topics_dir, assets_dir)
    dirs = media_dirs(props.timeline, fixture.resolve().parent, assets_dir)
    with _staged(render_dir, topics, props, dirs) as (binary, *flags):
        try:
            result = subprocess.run([binary, "studio", *flags], cwd=render_dir, check=False)
        except KeyboardInterrupt:
            return
    if result.returncode not in _PREVIEW_OK_RETURNCODES:
        raise RenderError(f"Remotion Studio exited with status {result.returncode}")
