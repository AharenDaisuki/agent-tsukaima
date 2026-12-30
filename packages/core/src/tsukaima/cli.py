"""Command-line interface for Tsukaima."""

from typing import Annotated

import typer

from tsukaima import __version__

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


@app.command()
def run(
    topic: Annotated[str, typer.Option("--topic", help="Topic id, for example mtg-weekly.")],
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
def render(
    fixture: Annotated[str, typer.Option("--fixture", help="Path to a Timeline JSON fixture.")],
) -> None:
    """Render a video from a Timeline fixture."""
    typer.echo(f"render is not implemented yet (fixture={fixture})", err=True)
    raise typer.Exit(code=1)
