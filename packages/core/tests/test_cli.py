from typer.testing import CliRunner

from tsukaima import __version__
from tsukaima.cli import app

runner = CliRunner()


def test_help_lists_placeholder_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "run" in result.stdout
    assert "render" in result.stdout
    assert "speak" in result.stdout
    assert "plan" in result.stdout
    assert "mcp" in result.stdout


def test_version_prints_package_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_run_is_not_implemented(tmp_path) -> None:
    out_dir = tmp_path / "episode"
    result = runner.invoke(
        app,
        ["run", "--topic", "example", "--week", "2027-W01", "--out", str(out_dir)],
    )
    assert result.exit_code == 1
    assert "not implemented" in result.stderr
    assert not out_dir.exists()


def test_render_rejects_invalid_fixture(tmp_path) -> None:
    fixture = tmp_path / "timeline.json"
    fixture.write_text("{}", encoding="utf-8")
    result = runner.invoke(app, ["render", "--fixture", str(fixture)])
    assert result.exit_code == 1
    assert "error:" in result.stderr
    assert list(tmp_path.iterdir()) == [fixture]


def test_render_rejects_missing_fixture(tmp_path) -> None:
    result = runner.invoke(app, ["render", "--fixture", str(tmp_path / "none.json")])
    assert result.exit_code == 1
    assert "error:" in result.stderr
