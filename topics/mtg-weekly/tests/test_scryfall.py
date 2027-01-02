import importlib.util
import inspect
import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from tsukaima.analysis import Analysis
from tsukaima.base import ContractError
from tsukaima.mcp_client import McpClient
from tsukaima.mcp_servers import resolve_mcp_servers
from tsukaima.sources import resolve_assets
from tsukaima.templates import discover_templates
from tsukaima.topic import load_topic

ROOT = Path(__file__).resolve().parents[3]
SERVER_DIR = ROOT / "packages" / "mcp-servers" / "scryfall-mcp"
CARDS_PY = SERVER_DIR / "cards.py"
SEARCH_PY = SERVER_DIR / "search.py"
SERVER_PY = SERVER_DIR / "server.py"
SNAKE_ID = "11111111-1111-4111-8111-111111111111"
OTHER_ID = "22222222-2222-4222-8222-222222222222"
FACE_ID = "33333333-3333-4333-8333-333333333333"
PNG = b"\x89PNG-fake-card-image"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

cards = _load("tsukaima_scryfall_cards", CARDS_PY)
search = _load("tsukaima_scryfall_search", SEARCH_PY)


def _card(card_id: str, name: str, set_code: str, artist: str, **extra):
    data = {
        "id": card_id,
        "name": name,
        "set": set_code,
        "artist": artist,
        "scryfall_uri": (
            f"https://scryfall.com/card/{set_code}/1/{name.lower().replace(' ', '-')}?utm=1"
        ),
        "image_uris": {
            "png": f"https://cards.scryfall.io/png/{card_id}.png",
            "art": f"https://cards.scryfall.io/art/{card_id}.webp",
            "art_crop": f"https://cards.scryfall.io/art_crop/{card_id}.jpg",
        },
    }
    data.update(extra)
    return data


SNAKE = _card(SNAKE_ID, "Snakeskin Veil", "tdm", "Monztre")
OTHER = _card(OTHER_ID, "Snakeskin Veil", "sta", "Other Artist")
FUZZY = _card(SNAKE_ID, "Snakeskin Veil", "tdm", "Monztre")
FACE = {
    "id": FACE_ID,
    "name": "Delver of Secrets // Insectile Aberration",
    "set": "isd",
    "scryfall_uri": "https://scryfall.com/card/isd/51/delver-of-secrets",
    "card_faces": [
        {
            "name": "Delver of Secrets",
            "artist": "Nils Hamm",
            "image_uris": {"png": f"https://cards.scryfall.io/png/{FACE_ID}.png"},
        }
    ],
}


class FakeFetch:
    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, url: str, accept: str) -> tuple[int, bytes]:
        self.calls.append(url)
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        if parsed.path == "/cards/named":
            name = (query.get("exact") or query.get("fuzzy") or [""])[0]
            if name == "Snakeskin Veil" and "exact" in query:
                return 200, json.dumps(SNAKE).encode()
            if name == "Snakeskin Veil" and "fuzzy" in query:
                return 200, json.dumps(FUZZY).encode()
            if name == "snakeskin veil" and "exact" in query:
                return 404, b"{}"
            if name == "snakeskin veil" and "fuzzy" in query:
                return 200, json.dumps(FUZZY).encode()
            if name == "Delver of Secrets" and "exact" in query:
                return 200, json.dumps(FACE).encode()
            return 404, b"{}"
        if parsed.path == "/cards/search":
            q = (query.get("q") or [""])[0]
            page = int((query.get("page") or ["1"])[0])
            if "Snakeskin Veil" in q:
                payload = {
                    "data": [SNAKE, OTHER],
                    "total_cards": 2,
                    "has_more": page == 1 and "page-two" in q,
                }
                return 200, json.dumps(payload).encode()
            if "Delver of Secrets" in q:
                payload = {"data": [FACE], "total_cards": 1, "has_more": False}
                return 200, json.dumps(payload).encode()
            if "c>=r" in q and "t:creature" in q:
                payload = {"data": [SNAKE], "total_cards": 1, "has_more": False}
                return 200, json.dumps(payload).encode()
            return 404, b"{}"
        if parsed.path == f"/cards/{SNAKE_ID}":
            return 200, json.dumps(SNAKE).encode()
        if parsed.path == f"/cards/{FACE_ID}":
            return 200, json.dumps(FACE).encode()
        if url.endswith(".png") or url.endswith(".webp") or url.endswith(".jpg"):
            return 200, PNG
        return 404, b"{}"


@pytest.fixture
def assets_home(tmp_path, monkeypatch):
    home = tmp_path / "assets" / "mtg-weekly"
    (home / "shared").mkdir(parents=True)
    (home / "episodes").mkdir()
    monkeypatch.setenv("TSUKAIMA_ASSETS_DIR", str(tmp_path / "assets"))
    return tmp_path / "assets"


@pytest.fixture
def client(assets_home):
    fetch = FakeFetch()
    api = cards.Scryfall(
        "mtg-weekly",
        fetch=fetch,
        sleep=lambda _: None,
        assets_dir=str(assets_home),
        episode_id="test",
    )
    api.fetch_log = fetch
    return api


def test_exact_match_returns_default_printing(client):
    found = client.resolve_card("Snakeskin Veil")
    assert [item["scryfall_id"] for item in found] == [SNAKE_ID]
    assert found[0]["artist"] == "Monztre"
    assert "png" in found[0]["image_kinds"]
    assert not any("/cards/search?" in url for url in client.fetch_log.calls)


def test_all_prints_lists_every_printing(client):
    found = client.resolve_card("Snakeskin Veil", all_prints=True)
    assert [item["scryfall_id"] for item in found] == [SNAKE_ID, OTHER_ID]
    assert any("/cards/search?" in url for url in client.fetch_log.calls)


def test_fuzzy_match_when_exact_misses(client):
    found = client.resolve_card("snakeskin veil")
    assert found[0]["name"] == "Snakeskin Veil"
    assert any("/cards/named?exact=" in url for url in client.fetch_log.calls)
    assert any("/cards/named?fuzzy=" in url for url in client.fetch_log.calls)


def test_unknown_card_returns_empty(client):
    assert client.resolve_card("Not A Real Card") == []


def test_double_faced_card_uses_first_face_with_image(client):
    found = client.resolve_card("Delver of Secrets")
    assert found[0]["face"] == "Delver of Secrets"
    assert found[0]["artist"] == "Nils Hamm"


def test_cache_art_writes_local_file_and_hits_cache(client):
    first = client.cache_art(SNAKE_ID, "png")
    downloads = [url for url in client.fetch_log.calls if url.endswith(".png")]
    second = client.cache_art(SNAKE_ID, "png")
    assert Path(first["path"]).is_file()
    assert first["metadata"]["image_kind"] == "png"
    assert first["credit"] == "Monztre"
    assert second["cache_hit"] is True
    assert [url for url in client.fetch_log.calls if url.endswith(".png")] == downloads


def test_illegal_kind_is_rejected(client):
    with pytest.raises(ContractError, match="unsupported image kind"):
        client.cache_art(SNAKE_ID, "small")


def test_missing_kind_is_rejected(client):
    with pytest.raises(ContractError, match="has no art image"):
        client.cache_art(FACE_ID, "art")


def test_search_compiles_structured_fields():
    compiled = search.compile_search(
        {
            "name": "Snakeskin Veil",
            "set_code": "tdm",
            "colors": ["R"],
            "color_match": "at_least",
            "types": ["creature"],
            "oracle_text": "draw a card",
        }
    )
    assert compiled["q"] == '!"Snakeskin Veil" set:tdm c>=r t:creature o:"draw a card"'
    identity = search.compile_search(
        {"color_identity": ["U"], "color_identity_match": "at_most", "mana_value": 3}
    )
    assert identity["q"] == "id<=u mv>=3"
    rarity = search.compile_search({"rarity": "mythic", "format": "standard"})
    assert rarity["q"] == "r:m f:standard"


def test_search_exclude_and_any_of():
    compiled = search.compile_search(
        {
            "types": ["creature"],
            "exclude": {"colors": ["R"], "color_match": "exactly"},
            "any_of": [{"set_code": "tdm"}, {"set_code": "sta"}],
        }
    )
    assert compiled["q"] == "t:creature -c:r ((set:tdm) or (set:sta))"


def test_oracle_text_requires_narrowing_field():
    with pytest.raises(ContractError, match="cannot be the only search field"):
        search.compile_search({"oracle_text": "draw a card"})
    with pytest.raises(ContractError, match="cannot be the only search field"):
        search.compile_search({"oracle_text": "draw a card", "kind": "png"})


def test_disabled_fields_stay_compilable_but_hidden():
    with pytest.raises(ContractError, match="disabled"):
        search.compile_search({"usd": 1.5, "set_code": "tdm"})
    compiled = search.compile_search({"usd": 1.5, "usd_match": "at_least"}, enabled_only=False)
    assert compiled["q"] == "usd>=1.5"
    assert "usd" in search.disabled_field_names()
    assert "name" in search.enabled_field_names()


def test_search_cards_returns_page_and_filters_kind(client):
    found = client.search_cards(colors=["R"], types=["creature"], kind="png")
    assert found["cards"][0]["scryfall_id"] == SNAKE_ID
    assert found["total_cards"] == 1
    assert found["has_more"] is False
    empty = client.search_cards(name="Missing Card")
    assert empty["cards"] == []
    assert empty["total_cards"] == 0


def test_get_card_returns_candidate(client):
    card = client.get_card(SNAKE_ID)
    assert card["name"] == "Snakeskin Veil"
    with pytest.raises(ContractError, match="unknown Scryfall card"):
        client.get_card("00000000-0000-4000-8000-000000000000")


def test_search_cards_tool_hides_commented_fields():
    server = _load("tsukaima_scryfall_server", SERVER_PY)
    params = inspect.signature(server.search_cards).parameters
    assert "name" in params
    assert "query" not in params
    assert "usd" not in params
    assert "oracle_regex" not in params


class FakeMcp:
    def __init__(self, api):
        self.api = api

    def call_tool(self, name, arguments=None):
        arguments = arguments or {}
        if name == "resolve_card":
            return self.api.resolve_card(
                arguments["name"], all_prints=arguments.get("all_prints", False)
            )
        if name == "cache_art":
            return self.api.cache_art(arguments["scryfall_id"], arguments.get("kind", "png"))
        raise AssertionError(name)


def test_resolve_assets_finds_snakeskin_veil(client, assets_home, monkeypatch):
    templates = discover_templates(ROOT / "packages/render/templates")
    topic = load_topic(ROOT / "topics", "mtg-weekly", templates)
    source = topic.asset_sources()["cards"]
    source._client = FakeMcp(client)
    monkeypatch.setattr("tsukaima.sources.load_source", lambda topic_dir, spec, interface: source)
    analysis = Analysis.from_file(ROOT / "fixtures/mtg-weekly/episodes/sample/analysis.json")
    snake = next(entity for entity in analysis.entities if entity.name == "Snakeskin Veil")
    resolved = resolve_assets(topic, [snake])
    paths = [item.path for item in resolved[0].candidates]
    assert len(resolved[0].candidates) == 1
    assert paths and all(path.is_file() for path in paths)
    assert resolved[0].candidates[0].metadata["image_kind"] == "png"
    downloads = [url for url in client.fetch_log.calls if url.endswith(".png")]
    assert len(downloads) == 1


LIVE = pytest.mark.skipif(
    os.environ.get("TSUKAIMA_SCRYFALL_TEST") != "1",
    reason="set TSUKAIMA_SCRYFALL_TEST=1",
)


@LIVE
def test_live_snakeskin_veil_hits_cache(assets_home):
    api = cards.Scryfall("mtg-weekly", assets_dir=str(assets_home), episode_id="live")
    found = api.resolve_card("Snakeskin Veil")
    assert found
    first = api.cache_art(found[0]["scryfall_id"], "png")
    second = api.cache_art(found[0]["scryfall_id"], "png")
    assert Path(first["path"]).is_file()
    assert second["cache_hit"] is True


@LIVE
def test_live_mcp_tools_return_local_path(assets_home):
    templates = discover_templates(ROOT / "packages/render/templates")
    topic = load_topic(ROOT / "topics", "mtg-weekly", templates)
    server = resolve_mcp_servers(topic)["scryfall"]
    with McpClient(server) as client:
        found = client.call_tool("resolve_card", {"name": "Snakeskin Veil"})
        searched = client.call_tool(
            "search_cards", {"name": "Snakeskin Veil", "set_code": found[0]["set"]}
        )
        card = client.call_tool("get_card", {"scryfall_id": found[0]["scryfall_id"]})
        cached = client.call_tool(
            "cache_art", {"scryfall_id": found[0]["scryfall_id"], "kind": "png"}
        )
        again = client.call_tool(
            "cache_art", {"scryfall_id": found[0]["scryfall_id"], "kind": "png"}
        )
    assert searched["cards"]
    assert card["scryfall_id"] == found[0]["scryfall_id"]
    assert Path(cached["path"]).is_file()
    assert again["cache_hit"] is True
