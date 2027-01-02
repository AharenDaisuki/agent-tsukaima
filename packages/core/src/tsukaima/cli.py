"""Command-line interface for Tsukaima."""

import csv
import io
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from tsukaima import __version__
from tsukaima.agents.pipeline import plan_episode, plan_fixture_dir
from tsukaima.assets import DEFAULT_MAX_IDLE_DAYS, CachePolicy, open_store
from tsukaima.env import load_env
from tsukaima.mcp_cli import call_tool, list_declared, list_tools, parse_tool_args
from tsukaima.render import RenderError, preview_fixture, render_fixture
from tsukaima.tts.pipeline import speak_fixture
from tsukaima.usage import AssetStats, EntityStats

FixtureOption = Annotated[Path, typer.Option("--fixture", help="Path to a Timeline JSON fixture.")]
TopicsOption = Annotated[
    Path | None,
    typer.Option(
        "--topics-dir", help="Directory that holds topics. Overrides TSUKAIMA_TOPICS_DIR."
    ),
]
AssetsOption = Annotated[
    Path | None,
    typer.Option(
        "--assets-dir",
        help="Directory that holds one asset directory per topic. Overrides TSUKAIMA_ASSETS_DIR.",
    ),
]
TopicOption = Annotated[str, typer.Option("--topic", help="Topic id, for example my-topic.")]

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Controllable multimodal weekly report agent.",
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Run Tsukaima commands."""
    load_env()


@app.command()
def run(
    topic: Annotated[str, typer.Option("--topic", help="Topic id, for example my-topic.")],
    week: Annotated[str, typer.Option("--week", help="ISO week, for example 2027-W01.")],
    out: Annotated[str, typer.Option("--out", help="Output directory for this episode.")],
) -> None:
    """Generate one weekly report episode."""
    typer.echo(
        f"run is not implemented yet (topic={topic}, week={week}, out={out})",
        err=True,
    )
    raise typer.Exit(code=1)


@app.command()
def plan(
    topic: TopicOption,
    week: Annotated[str, typer.Option("--week", help="ISO week, for example 2027-W01.")],
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Output directory. Defaults to outputs/<topic>/<week>/."),
    ] = None,
    snapshot: Annotated[
        Path | None,
        typer.Option("--from-snapshot", help="Reuse a local snapshot instead of fetching data."),
    ] = None,
    topics_dir: TopicsOption = None,
    assets_dir: AssetsOption = None,
) -> None:
    """Plan analysis, script, and Timeline for one episode."""
    with _reported():
        target = plan_episode(
            topic,
            week,
            out or plan_fixture_dir(topic, week),
            snapshot_path=snapshot,
            topics_dir=topics_dir,
            assets_dir=assets_dir,
        )
    typer.echo(f"Wrote {target}")


@app.command()
def render(
    fixture: FixtureOption,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Output MP4. Defaults to outputs/<topic>/<episode>.mp4."),
    ] = None,
    topics_dir: TopicsOption = None,
    assets_dir: AssetsOption = None,
) -> None:
    """Render a video from a Timeline fixture."""
    with _reported():
        target = render_fixture(fixture, out, topics_dir, assets_dir)
    typer.echo(f"Rendered {target}")


@app.command()
def speak(
    fixture: FixtureOption,
    out: Annotated[
        Path | None,
        typer.Option(
            "--out",
            help="Aligned Timeline JSON. Defaults under outputs/<topic>/<episode>/.",
        ),
    ] = None,
    topics_dir: TopicsOption = None,
    assets_dir: AssetsOption = None,
) -> None:
    """Synthesize narration and write an aligned Timeline."""
    with _reported():
        target = speak_fixture(fixture, out, topics_dir, assets_dir)
    typer.echo(f"Wrote {target}")


@app.command()
def preview(
    fixture: FixtureOption, topics_dir: TopicsOption = None, assets_dir: AssetsOption = None
) -> None:
    """Open a Timeline fixture in Remotion Studio."""
    with _reported():
        preview_fixture(fixture, topics_dir, assets_dir)


@contextmanager
def _reported() -> Iterator[None]:
    try:
        yield
    except (ValueError, OSError, RenderError) as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(code=1) from exc


class GroupBy(StrEnum):
    asset = "asset"
    entity = "entity"


class OutputFormat(StrEnum):
    table = "table"
    json = "json"
    csv = "csv"


assets_app = typer.Typer(no_args_is_help=True, help="Inspect and clean up shared assets.")
app.add_typer(assets_app, name="assets")

mcp_app = typer.Typer(no_args_is_help=True, help="List and call MCP servers declared by a topic.")
app.add_typer(mcp_app, name="mcp")

ServerOption = Annotated[str, typer.Option("--server", help="Declared MCP name, for example feed.")]


@mcp_app.command("list")
def mcp_list(topic: TopicOption, topics_dir: TopicsOption = None) -> None:
    """List the MCP servers declared by a topic."""
    with _reported():
        rows = list_declared(topic, topics_dir)
    typer.echo(json.dumps(rows, indent=2, ensure_ascii=False))


@mcp_app.command("tools")
def mcp_tools(
    topic: TopicOption,
    server: ServerOption,
    topics_dir: TopicsOption = None,
    assets_dir: AssetsOption = None,
) -> None:
    """Start one declared MCP server and list its tools."""
    with _reported():
        names = list_tools(topic, server, topics_dir=topics_dir, assets_dir=assets_dir)
    typer.echo(json.dumps(names, indent=2, ensure_ascii=False))


@mcp_app.command("call")
def mcp_call(
    topic: TopicOption,
    server: ServerOption,
    tool: Annotated[str, typer.Option("--tool", help="Tool name, for example echo.")],
    args: Annotated[str, typer.Option("--args", help="JSON object of tool arguments.")] = "{}",
    topics_dir: TopicsOption = None,
    assets_dir: AssetsOption = None,
) -> None:
    """Start one declared MCP server, call a tool, and print the JSON result."""
    with _reported():
        result = call_tool(
            topic,
            server,
            tool,
            parse_tool_args(args),
            topics_dir=topics_dir,
            assets_dir=assets_dir,
        )
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))


def _table(rows: list[list[str]]) -> str:
    widths = [max(len(cell) for cell in column) for column in zip(*rows, strict=True)]
    return "\n".join(
        "  ".join(cell.ljust(w) for cell, w in zip(row, widths, strict=True)).rstrip()
        for row in rows
    )


def _entity(stats: AssetStats | EntityStats) -> str:
    return f"{stats.entity_kind}: {stats.entity_name}" if stats.entity_kind else "-"


@assets_app.command()
def stats(
    topic: TopicOption,
    since: Annotated[datetime | None, typer.Option(help="Count uses from this date (UTC).")] = None,
    until: Annotated[datetime | None, typer.Option(help="Count uses before this date (UTC).")] = (
        None
    ),
    by: Annotated[GroupBy, typer.Option(help="Group uses by asset or entity.")] = GroupBy.asset,
    output: Annotated[OutputFormat, typer.Option("--format", help="Output format.")] = (
        OutputFormat.table
    ),
    assets_dir: AssetsOption = None,
) -> None:
    """Show how often shared assets were used."""
    with _reported():
        found = open_store(topic, assets_dir).usage_stats(since, until, by.value)
    rows = [s.model_dump(mode="json") for s in found]

    if output == OutputFormat.json:
        typer.echo(json.dumps(rows, indent=2, ensure_ascii=False))
    elif output == OutputFormat.csv:
        model = EntityStats if by == GroupBy.entity else AssetStats
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(model.model_fields), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            if "metadata" in row:
                row["metadata"] = json.dumps(row["metadata"], ensure_ascii=False)
            writer.writerow(row)
        typer.echo(buffer.getvalue(), nl=False)
    elif not found:
        typer.echo("No asset usage recorded.")
    else:
        extra = "assets" if by == GroupBy.entity else "cached"
        lead = ["entity"] if by == GroupBy.entity else ["asset", "entity"]
        table = [[*lead, "uses", "first used", "last used", "hit rate", extra]]
        for s in found:
            if isinstance(s, EntityStats):
                names, tail = [_entity(s)], str(s.assets)
            else:
                names, tail = [f"{s.namespace}/{s.key}", _entity(s)], "yes" if s.cached else "no"
            table.append(
                [
                    *names,
                    str(s.uses),
                    s.first_used.date().isoformat(),
                    s.last_used.date().isoformat(),
                    f"{s.hit_rate:.0%}",
                    tail,
                ]
            )
        typer.echo(_table(table))


@assets_app.command()
def prune(
    topic: TopicOption,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Only list what would go.")] = False,
    max_idle_days: Annotated[
        int, typer.Option(min=0, help="Days an unused asset is kept.")
    ] = DEFAULT_MAX_IDLE_DAYS,
    max_bytes: Annotated[
        int | None, typer.Option(min=0, help="Evict the least used assets above this size.")
    ] = None,
    assets_dir: AssetsOption = None,
) -> None:
    """Delete cached media that has gone unused. Usage records are kept."""
    with _reported():
        policy = CachePolicy(max_idle_days=max_idle_days, max_bytes=max_bytes)
        removed = open_store(topic, assets_dir).prune(policy, dry_run=dry_run)
    for item in removed:
        typer.echo(
            f"{item.namespace}/{item.key}  {item.reason}  uses={item.uses}  "
            f"last={item.last_used.date()}  bytes={item.size}"
        )
    verb = "Would remove" if dry_run else "Removed"
    typer.echo(f"{verb} {len(removed)} assets ({sum(i.size for i in removed)} bytes).")
