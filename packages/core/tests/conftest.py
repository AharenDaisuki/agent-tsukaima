import shutil
from pathlib import Path

import pytest

from tsukaima.assets import media_dirs
from tsukaima.base import read_json
from tsukaima.templates import discover_templates
from tsukaima.timeline import Timeline
from tsukaima.topic import load_topic

ROOT = Path(__file__).resolve().parents[3]
RENDER = ROOT / "packages" / "render"
TOPIC = "test-topic"
EPISODE = ROOT / "fixtures" / TOPIC / "episodes" / "one"


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    monkeypatch.delenv("TSUKAIMA_TOPICS_DIR", raising=False)
    monkeypatch.delenv("TSUKAIMA_MCP_SERVERS_DIR", raising=False)
    monkeypatch.delenv("TSUKAIMA_ASSETS_DIR", raising=False)
    monkeypatch.delenv("TSUKAIMA_TTS_BACKEND", raising=False)
    monkeypatch.setenv("TSUKAIMA_RENDER_DIR", str(RENDER))


@pytest.fixture
def root():
    return ROOT


@pytest.fixture
def render_dir():
    return RENDER


@pytest.fixture
def builtin():
    return discover_templates(RENDER / "templates")


@pytest.fixture
def topics_dir(tmp_path):
    ignore = shutil.ignore_patterns("__pycache__")
    shutil.copytree(ROOT / "topics" / TOPIC, tmp_path / "topics" / TOPIC, ignore=ignore)
    return tmp_path / "topics"


@pytest.fixture
def topic(topics_dir, builtin):
    return load_topic(topics_dir, TOPIC, builtin)


@pytest.fixture
def assets_dir(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "assets" / TOPIC, tmp_path / "assets" / TOPIC)
    monkeypatch.setenv("TSUKAIMA_ASSETS_DIR", str(tmp_path / "assets"))
    return tmp_path / "assets"


@pytest.fixture
def fixtures(tmp_path, assets_dir):
    return Path(shutil.copytree(EPISODE, tmp_path / "fixture"))


@pytest.fixture
def timeline_data():
    return read_json(EPISODE / "timeline.json")


@pytest.fixture
def media(fixtures, assets_dir, timeline_data):
    return media_dirs(Timeline.model_validate(timeline_data), fixtures, assets_dir)


@pytest.fixture
def analysis_data():
    return read_json(EPISODE / "analysis.json")
