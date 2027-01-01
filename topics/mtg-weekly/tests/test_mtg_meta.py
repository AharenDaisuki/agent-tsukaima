import importlib.util
import json
import os
import sys
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from tsukaima.base import ContractError
from tsukaima.mcp_client import McpClient
from tsukaima.mcp_servers import resolve_mcp_servers
from tsukaima.sources import DateWindow
from tsukaima.templates import discover_templates
from tsukaima.topic import load_topic

ROOT = Path(__file__).resolve().parents[3]
SERVER_DIR = ROOT / "packages" / "mcp-servers" / "mtg-meta-mcp"
END = "2026-12-31"
DAYS = 7


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

constants = _load("mtg_meta_constants", SERVER_DIR / "constants.py")
statistics = _load("mtg_meta_statistics", SERVER_DIR / "stats_fns.py")
splitter = _load("mtg_meta_splitter", SERVER_DIR / "splitter.py")
card_impact = _load("mtg_meta_card_impact", SERVER_DIR / "card_impact.py")
classify = _load("mtg_meta_classify", SERVER_DIR / "classify.py")
yaml_lite = _load("mtg_meta_yaml", SERVER_DIR / "yaml_lite.py")
weekly = _load("mtg_meta_weekly", SERVER_DIR / "weekly.py")
models = _load("mtg_meta_models", SERVER_DIR / "models.py")
winrate = _load("mtg_meta_winrate", SERVER_DIR / "winrate.py")


def _json(payload) -> bytes:
    return json.dumps(payload).encode()


def _videre_page(rows, *, has_more=False, next_offset=None, limit=500, offset=0):
    return {
        "object": "list",
        "meta": {
            "limit": limit,
            "offset": offset,
            "has_more": has_more,
            "next_offset": next_offset,
        },
        "data": rows,
    }


def _deck(deck_id, event_id, player, archetype, cards, event_type="Challenge"):
    return {
        "id": deck_id,
        "event_id": event_id,
        "player": player,
        "mainboard": [{"name": name, "quantity": qty} for name, qty in cards],
        "sideboard": [],
        "date": "2026-12-29T00:00:00.000Z",
        "format": "Standard",
        "archetype": archetype,
        "event_name": "Standard Challenge 32",
        "event_type": event_type,
    }


VIDERE_EVENTS_P1 = [
    {
        "id": 1,
        "name": "Standard Challenge 32",
        "date": "2026-12-29T00:00:00.000Z",
        "format": "Standard",
        "kind": "Challenge",
        "rounds": 6,
        "players": 4,
    }
]
VIDERE_EVENTS_P2 = [
    {
        "id": 2,
        "name": "Standard League",
        "date": "2026-12-30T00:00:00.000Z",
        "format": "Standard",
        "kind": "League",
        "rounds": 5,
        "players": 1,
    },
    {
        "id": 3,
        "name": "Standard Showcase Qualifier",
        "date": "2026-12-29T00:00:00.000Z",
        "format": "Standard",
        "kind": "Showcase",
        "rounds": 8,
        "players": 8,
    },
    {
        "id": 4,
        "name": "Standard Preliminary",
        "date": "2026-12-29T00:00:00.000Z",
        "format": "Standard",
        "kind": "Preliminary",
        "rounds": 4,
        "players": 8,
    },
    {
        "id": 5,
        "name": "Standard RC Super Qualifier",
        "date": "2026-12-28T00:00:00.000Z",
        "format": "Standard",
        "kind": "Qualifier",
        "rounds": 8,
        "players": 8,
    },
]
VIDERE_DECKS = [
    _deck(11, 1, "alice", "Izzet Prowess", [("Slickshot Show-Off", 4), ("Mountain", 20)]),
    _deck(12, 1, "bob", "Izzet Prowess", [("Slickshot Show-Off", 2), ("Opt", 4), ("Mountain", 18)]),
    _deck(13, 1, "carol", "Azorius Control", [("No More Lies", 4), ("Plains", 20)]),
    _deck(14, 1, "dave", "Azorius Control", [("No More Lies", 3), ("Plains", 21)]),
    _deck(
        21,
        2,
        "erin",
        "Mono-Red Aggro",
        [("Hired Claw", 4), ("Mountain", 20)],
        event_type="League",
    ),
    _deck(
        31,
        3,
        "fay",
        "Dimir Midrange",
        [("Deep-Cavern Bat", 4), ("Island", 20)],
        event_type="Showcase",
    ),
    _deck(
        41,
        4,
        "gus",
        "Gruul Prowess",
        [("Questing Druid", 4), ("Mountain", 20)],
        event_type="Preliminary",
    ),
    _deck(
        51,
        5,
        "hana",
        "Domain Ramp",
        [("Up the Beanstalk", 4), ("Forest", 20)],
        event_type="Qualifier",
    ),
]
VIDERE_STANDINGS = [
    {
        "event_id": 1,
        "rank": 1,
        "player": "alice",
        "record": "2-0-0",
        "points": 6,
        "archetype": "Izzet Prowess",
        "event_type": "Challenge",
        "deck_id": 11,
    },
    {
        "event_id": 1,
        "rank": 2,
        "player": "carol",
        "record": "1-1-0",
        "points": 3,
        "archetype": "Azorius Control",
        "event_type": "Challenge",
        "deck_id": 13,
    },
    {
        "event_id": 1,
        "rank": 3,
        "player": "bob",
        "record": "1-1-0",
        "points": 3,
        "archetype": "Izzet Prowess",
        "event_type": "Challenge",
        "deck_id": 12,
    },
    {
        "event_id": 1,
        "rank": 4,
        "player": "dave",
        "record": "0-2-0",
        "points": 0,
        "archetype": "Azorius Control",
        "event_type": "Challenge",
        "deck_id": 14,
    },
    {
        "event_id": 2,
        "rank": 1,
        "player": "erin",
        "record": "5-0-0",
        "points": 15,
        "archetype": "Mono-Red Aggro",
        "event_type": "League",
        "deck_id": 21,
    },
    {
        "event_id": 3,
        "rank": 1,
        "player": "fay",
        "record": "3-0-0",
        "points": 9,
        "archetype": "Dimir Midrange",
        "event_type": "Showcase",
        "deck_id": 31,
    },
    {
        "event_id": 4,
        "rank": 1,
        "player": "gus",
        "record": "3-0-0",
        "points": 9,
        "archetype": "Gruul Prowess",
        "event_type": "Preliminary",
        "deck_id": 41,
    },
    {
        "event_id": 5,
        "rank": 1,
        "player": "hana",
        "record": "6-0-0",
        "points": 18,
        "archetype": "Domain Ramp",
        "event_type": "Qualifier",
        "deck_id": 51,
    },
]
VIDERE_MATCHES = [
    {
        "id": 101,
        "event_id": 1,
        "round": 1,
        "player": "alice",
        "opponent": "carol",
        "record": "2-0-0",
        "result": "win",
        "isbye": False,
        "event_type": "Challenge",
    },
    {
        "id": 102,
        "event_id": 1,
        "round": 1,
        "player": "carol",
        "opponent": "alice",
        "record": "0-2-0",
        "result": "loss",
        "isbye": False,
        "event_type": "Challenge",
    },
    {
        "id": 103,
        "event_id": 1,
        "round": 2,
        "player": "alice",
        "opponent": "dave",
        "record": "2-1-0",
        "result": "win",
        "isbye": False,
        "event_type": "Challenge",
    },
    {
        "id": 104,
        "event_id": 1,
        "round": 2,
        "player": "bob",
        "opponent": "carol",
        "record": "2-0-0",
        "result": "win",
        "isbye": False,
        "event_type": "Challenge",
    },
    {
        "id": 105,
        "event_id": 1,
        "round": 3,
        "player": "bob",
        "opponent": None,
        "record": "2-0-0",
        "result": "win",
        "isbye": True,
        "event_type": "Challenge",
    },
    {
        "id": 201,
        "event_id": 2,
        "round": 1,
        "player": "erin",
        "opponent": "ghost",
        "record": "2-0-0",
        "result": "win",
        "isbye": False,
        "event_type": "League",
    },
]

ANALYZER_INDEX = [
    {
        "id": "videre-1",
        "name": "Standard Challenge 32",
        "date": "2026-12-29",
        "format": "Standard",
        "source": "videre",
        "tabletop": False,
        "path": "2026-12/videre-1.json",
    },
    {
        "id": "melee-9",
        "name": "Standard Regional Championship",
        "date": "2026-12-28",
        "format": "Standard",
        "source": "melee",
        "tabletop": True,
        "path": "2026-12/melee-9.json",
    },
]
ANALYZER_YAML = """
format: Standard
archetypes:
  - name: Izzet Prowess
    signatureCards:
      - name: "Slickshot Show-Off"
        minCopies: 4
  - name: Azorius Control
    signatureCards:
      - name: "No More Lies"
        minCopies: 3
"""
ANALYZER_MELEE_EVENT = {
    "meta": {
        "id": "melee-9",
        "name": "Standard Regional Championship",
        "date": "2026-12-28",
        "source": "melee",
        "tabletop": True,
    },
    "players": {
        "ivy": {
            "name": "ivy",
            "rank": 1,
            "points": 18,
            "matchRecord": "6-0-0",
            "decklistIds": ["md1"],
        }
    },
    "decklists": {
        "md1": {
            "playerId": "ivy",
            "mainboard": [
                {"cardName": "Temporary Lockdown", "quantity": 4},
                {"cardName": "Plains", "quantity": 20},
            ],
            "sideboard": [],
        }
    },
    "rounds": {
        "1": {
            "matches": [
                {
                    "player1Id": "ivy",
                    "player2Id": "jay",
                    "result": "2-0-0",
                    "winnerId": "ivy",
                }
            ]
        }
    },
}
ANALYZER_EVENT = {
    "meta": {
        "id": "videre-1",
        "name": "Standard Challenge 32",
        "date": "2026-12-29",
        "source": "videre",
        "tabletop": False,
    },
    "players": {
        "alice": {
            "name": "alice",
            "rank": 1,
            "points": 6,
            "matchRecord": "2-0-0",
            "decklistIds": ["d1"],
        },
        "bob": {
            "name": "bob",
            "rank": 2,
            "points": 3,
            "matchRecord": "1-1-0",
            "decklistIds": ["d2"],
        },
        "carol": {
            "name": "carol",
            "rank": 3,
            "points": 3,
            "matchRecord": "1-1-0",
            "decklistIds": ["d3"],
        },
    },
    "decklists": {
        "d1": {
            "playerId": "alice",
            "mainboard": [
                {"cardName": "Slickshot Show-Off", "quantity": 4},
                {"cardName": "Mountain", "quantity": 20},
            ],
            "sideboard": [],
        },
        "d2": {
            "playerId": "bob",
            "mainboard": [
                {"cardName": "Slickshot Show-Off", "quantity": 4},
                {"cardName": "Opt", "quantity": 2},
                {"cardName": "Mountain", "quantity": 18},
            ],
            "sideboard": [],
        },
        "d3": {
            "playerId": "carol",
            "mainboard": [
                {"cardName": "No More Lies", "quantity": 4},
                {"cardName": "Plains", "quantity": 20},
            ],
            "sideboard": [],
        },
    },
    "rounds": {
        "1": {
            "matches": [
                {
                    "player1Id": "alice",
                    "player2Id": "carol",
                    "result": "2-0-0",
                    "winnerId": "alice",
                }
            ]
        },
        "2": {
            "matches": [
                {
                    "player1Id": "bob",
                    "player2Id": "carol",
                    "result": "2-1-0",
                    "winnerId": "bob",
                }
            ]
        },
    },
}
PIONEER_INDEX = [
    {
        "id": "videre-p1",
        "name": "Pioneer Challenge 32",
        "date": "2026-12-29",
        "format": "Pioneer",
        "source": "videre",
        "tabletop": False,
        "path": "2026-12/videre-p1.json",
    }
]
PIONEER_EVENT = {
    "meta": {
        "id": "videre-p1",
        "name": "Pioneer Challenge 32",
        "date": "2026-12-29",
        "source": "videre",
        "tabletop": False,
    },
    "players": {
        "pia": {"name": "pia", "rank": 1, "decklistIds": ["pd1"]},
        "qin": {"name": "qin", "rank": 2, "decklistIds": ["pd2"]},
    },
    "decklists": {
        "pd1": {
            "playerId": "pia",
            "mainboard": [{"cardName": "Treasure Cruise", "quantity": 4}],
            "sideboard": [],
        },
        "pd2": {
            "playerId": "qin",
            "mainboard": [{"cardName": "Fatal Push", "quantity": 4}],
            "sideboard": [],
        },
    },
    "rounds": {
        "1": {
            "matches": [
                {"player1Id": "pia", "player2Id": "qin", "result": "2-0-0", "winnerId": "pia"}
            ]
        }
    },
}
PIONEER_YAML = """
format: Pioneer
archetypes:
  - name: Izzet Phoenix
    signatureCards:
      - name: "Treasure Cruise"
        minCopies: 4
"""


class FakeFetch:
    def __init__(self):
        self.calls: list[str] = []
        self.fail = False
        self.analyzer_event = ANALYZER_EVENT

    def __call__(self, url: str, accept: str) -> tuple[int, bytes]:
        self.calls.append(url)
        if self.fail:
            raise ContractError(f"cannot fetch {url}: offline")
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        if parsed.netloc == "api.videreproject.com":
            return self._videre(parsed.path, query)
        if "mtg-meta-analyzer" in parsed.path or "mtg-meta-analyzer" in url:
            return self._analyzer(url)
        return 404, b"{}"

    def _videre(self, path: str, query: dict) -> tuple[int, bytes]:
        offset = int((query.get("offset") or ["0"])[0])
        fmt = path.rsplit("/", 1)[-1]
        if fmt == "Pioneer":
            if path.startswith("/events/"):
                return 200, _json(
                    _videre_page(
                        [
                            {
                                "id": 9,
                                "name": "Pioneer Challenge 32",
                                "date": "2026-12-29T00:00:00.000Z",
                                "format": "Pioneer",
                                "kind": "Challenge",
                                "rounds": 6,
                                "players": 2,
                            }
                        ]
                    )
                )
            if path.startswith("/decks/"):
                return 200, _json(
                    _videre_page(
                        [
                            _deck(91, 9, "pia", "Izzet Phoenix", [("Treasure Cruise", 4)]),
                            _deck(92, 9, "qin", "Rakdos Midrange", [("Fatal Push", 4)]),
                        ]
                    )
                )
            if path.startswith("/standings/"):
                return 200, _json(
                    _videre_page(
                        [
                            {
                                "event_id": 9,
                                "rank": 1,
                                "player": "pia",
                                "archetype": "Izzet Phoenix",
                                "event_type": "Challenge",
                                "deck_id": 91,
                            },
                            {
                                "event_id": 9,
                                "rank": 2,
                                "player": "qin",
                                "archetype": "Rakdos Midrange",
                                "event_type": "Challenge",
                                "deck_id": 92,
                            },
                        ]
                    )
                )
            if path.startswith("/matches/"):
                return 200, _json(
                    _videre_page(
                        [
                            {
                                "id": 901,
                                "event_id": 9,
                                "round": 1,
                                "player": "pia",
                                "opponent": "qin",
                                "record": "2-0-0",
                                "result": "win",
                                "isbye": False,
                                "event_type": "Challenge",
                            }
                        ]
                    )
                )
        if path.startswith("/events/"):
            if offset == 0:
                return 200, _json(
                    _videre_page(VIDERE_EVENTS_P1, has_more=True, next_offset=1, offset=0)
                )
            return 200, _json(_videre_page(VIDERE_EVENTS_P2, offset=offset))
        if path.startswith("/decks/"):
            return 200, _json(_videre_page(VIDERE_DECKS))
        if path.startswith("/standings/"):
            return 200, _json(_videre_page(VIDERE_STANDINGS))
        if path.startswith("/matches/"):
            return 200, _json(_videre_page(VIDERE_MATCHES))
        return 404, b"{}"

    def _analyzer(self, url: str) -> tuple[int, bytes]:
        if url.endswith("/data/standard/index.json"):
            return 200, _json(ANALYZER_INDEX)
        if url.endswith("/data/pioneer/index.json"):
            return 200, _json(PIONEER_INDEX)
        if url.endswith("/data/archetypes/standard.yaml"):
            return 200, ANALYZER_YAML.encode()
        if url.endswith("/data/archetypes/pioneer.yaml"):
            return 200, PIONEER_YAML.encode()
        if url.endswith("/data/standard/2026-12/videre-1.json"):
            return 200, _json(self.analyzer_event)
        if url.endswith("/data/standard/2026-12/melee-9.json"):
            return 200, _json(ANALYZER_MELEE_EVENT)
        if url.endswith("/data/pioneer/2026-12/videre-p1.json"):
            return 200, _json(PIONEER_EVENT)
        return 404, b"{}"


@pytest.fixture
def assets_home(tmp_path, monkeypatch):
    home = tmp_path / "assets" / "mtg-weekly"
    (home / "shared").mkdir(parents=True)
    (home / "episodes").mkdir()
    monkeypatch.setenv("TSUKAIMA_ASSETS_DIR", str(tmp_path / "assets"))
    return tmp_path / "assets"


@pytest.fixture
def stats(assets_home):
    fetch = FakeFetch()
    api = weekly.MetaStats(
        "mtg-weekly",
        fetch=fetch,
        assets_dir=str(assets_home),
        today=date.fromisoformat(END),
    )
    api.fetch_log = fetch
    return api


def test_fisher_and_bh_rank_small_tables():
    p_value = statistics.fisher_exact_test(8, 2, 2, 8)
    assert 0 < p_value < 0.05
    adjusted = statistics.benjamini_hochberg([0.01, 0.04, 0.03])
    assert adjusted[0] <= adjusted[2] <= adjusted[1]


def test_signature_classification_and_yaml():
    archetypes = yaml_lite.parse_archetype_yaml(ANALYZER_YAML)
    prowess = models.Decklist(
        id="d1",
        player_id="alice",
        mainboard=[models.CardCount("Slickshot Show-Off", 4)],
        sideboard=[],
    )
    other = models.Decklist(
        id="d2",
        player_id="bob",
        mainboard=[models.CardCount("Opt", 4)],
        sideboard=[],
    )
    assert classify.classify_deck(prowess, archetypes) == "Izzet Prowess"
    assert classify.classify_deck(other, archetypes) == "Other"


def _toy_tournaments():
    tournaments = []
    players = {}
    decklists = {}
    matches = []
    for i in range(12):
        pid = f"p{i}"
        copies = 4 if i < 6 else 0
        deck_id = f"d{i}"
        decklists[deck_id] = models.Decklist(
            id=deck_id,
            player_id=pid,
            mainboard=[
                models.CardCount("Flex Spell", copies),
                models.CardCount("Core Spell", 4),
                models.CardCount("Opt", 2 if i % 2 == 0 else 0),
            ],
            sideboard=[],
            archetype="Izzet Prowess",
        )
        players[pid] = models.Player(
            id=pid,
            name=pid,
            rank=i + 1,
            decklist_ids=[deck_id],
            archetype="Izzet Prowess",
        )
    for i in range(12):
        oid = f"o{i}"
        deck_id = f"od{i}"
        decklists[deck_id] = models.Decklist(
            id=deck_id,
            player_id=oid,
            mainboard=[models.CardCount("No More Lies", 4)],
            sideboard=[],
            archetype="Azorius Control",
        )
        players[oid] = models.Player(
            id=oid,
            name=oid,
            decklist_ids=[deck_id],
            archetype="Azorius Control",
        )
        winner = f"p{i}" if i < 6 else oid
        matches.append(
            models.Match(player1_id=f"p{i}", player2_id=oid, winner_id=winner, result="2-1-0")
        )
    tournaments.append(
        models.Tournament(
            id="t1",
            name="Standard Challenge 32",
            date=date(2026, 12, 29),
            kind="Challenge",
            source="videre",
            tabletop=False,
            players=players,
            decklists=decklists,
            matches=matches,
        )
    )
    return tournaments


def test_splitter_groups_and_auto_scan():
    tournaments = _toy_tournaments()
    mapping = winrate.build_player_archetypes(tournaments)
    split = splitter.split_by_card(
        tournaments, mapping, "Izzet Prowess", "Flex Spell", "binary", threshold=4
    )
    labels = [row["label"] for row in split["group_rows"]]
    assert "4 copies" in labels
    assert "< 4 copies" in labels
    scanned = splitter.auto_scan_cards(
        tournaments,
        mapping,
        "Izzet Prowess",
        ["Flex Spell", "Core Spell"],
        min_group_size=4,
    )
    assert scanned
    assert scanned[0]["card"] == "Flex Spell"
    assert scanned[0]["adjusted_p"] <= 1


def test_card_impact_needs_samples_and_returns_intervals():
    tournaments = _toy_tournaments()
    mapping = winrate.build_player_archetypes(tournaments)
    missing = card_impact.analyze_card_impact(
        tournaments, mapping, "Izzet Prowess", min_observations=30
    )
    assert "Insufficient data" in missing["error"]
    result = card_impact.analyze_card_impact(
        tournaments, mapping, "Izzet Prowess", min_observations=8, max_features=4
    )
    assert "regression" in result
    names = [item["name"] for item in result["regression"]["coefficients"]]
    assert "Flex Spell" in names
    coef = next(
        item for item in result["regression"]["coefficients"] if item["name"] == "Flex Spell"
    )
    assert coef["lower"] <= coef["coefficient"] <= coef["upper"]


def test_filters_pagination_and_independent_sources(stats):
    share = stats.get_weekly_metagame_share("Standard", DAYS, end=END)
    assert set(share["sources"]) == {"videre", "analyzer"}
    videre_names = {row["archetype"] for row in share["sources"]["videre"]["archetypes"]}
    analyzer_names = {row["archetype"] for row in share["sources"]["analyzer"]["archetypes"]}
    assert "Mono-Red Aggro" in videre_names
    assert "Dimir Midrange" in videre_names
    assert "Domain Ramp" in videre_names
    assert "Gruul Prowess" not in videre_names
    assert "Mono-Red Aggro" not in analyzer_names
    assert "Other" not in analyzer_names
    assert share["sources"]["analyzer"]["sample"]["events"] == 1
    assert share["sources"]["videre"]["sample"]["league_sample_note"]
    assert "Showcase" in share["sources"]["videre"]["sample"]["kinds"]
    assert "Qualifier" in share["sources"]["videre"]["sample"]["kinds"]
    assert "Preliminary" not in share["sources"]["videre"]["sample"]["kinds"]
    assert share["sources"]["analyzer"]["sample"]["tabletop"] is False
    urls = stats.fetch_log.calls
    assert any("offset=1" in url for url in urls)
    assert any("melee-9" in url for url in urls)


def test_six_tools_return_segment_fields(stats):
    share = stats.get_weekly_metagame_share(source="videre", end=END)
    matrix = stats.get_archetype_winrate_matrix(source="videre", end=END)
    top8 = stats.get_top8_decks(source="videre", end=END)
    iteration = stats.get_deck_iteration(source="videre", end=END)
    pickup = stats.get_pickup_decklists(source="videre", end=END)
    breakout = stats.get_breakout_cards(source="videre", end=END)
    row = share["sources"]["videre"]["archetypes"][0]
    assert {"archetype", "share_pct", "delta_pct"} <= set(row)
    matrix_row = matrix["sources"]["videre"]["archetypes"][0]
    assert {"archetype", "win_rate_pct", "matches", "matchups"} <= set(matrix_row)
    assert top8["sources"]["videre"]["decks"]
    assert all(deck["rank"] <= 8 for deck in top8["sources"]["videre"]["decks"])
    assert "League" not in {deck["event"] for deck in top8["sources"]["videre"]["decks"]}
    item = iteration["sources"]["videre"]["archetypes"][0]
    assert "winrate_splitter" in item and "card_impact" in item
    assert "error" in item["card_impact"] or "regression" in item["card_impact"]
    assert "decks" in pickup["sources"]["videre"]
    assert "cards" in breakout["sources"]["videre"]


def test_repeat_call_matches_and_offline_reads_cache(stats):
    first = stats.get_weekly_metagame_share(source="analyzer", end=END)
    second = stats.get_weekly_metagame_share(source="analyzer", end=END)
    assert first == second
    stats.fetch_log.fail = True
    cached = stats.get_weekly_metagame_share(source="analyzer", end=END)
    assert cached == first


def test_offline_reads_refreshed_cache(stats):
    first = stats.get_weekly_metagame_share(source="analyzer", end=END)
    updated = json.loads(json.dumps(ANALYZER_EVENT))
    updated["players"]["dave"] = {
        "name": "dave",
        "rank": 4,
        "points": 0,
        "matchRecord": "0-2-0",
        "decklistIds": ["d4"],
    }
    updated["decklists"]["d4"] = {
        "playerId": "dave",
        "mainboard": [
            {"cardName": "Duress", "quantity": 4},
            {"cardName": "Swamp", "quantity": 20},
        ],
        "sideboard": [],
    }
    stats.fetch_log.analyzer_event = updated
    second = stats.get_weekly_metagame_share(source="analyzer", end=END)
    assert second != first
    stats.fetch_log.fail = True
    cached = stats.get_weekly_metagame_share(source="analyzer", end=END)
    assert cached == second


def test_missing_cache_fails_offline(assets_home):
    fetch = FakeFetch()
    fetch.fail = True
    api = weekly.MetaStats(
        "mtg-weekly",
        fetch=fetch,
        assets_dir=str(assets_home),
        today=date.fromisoformat(END),
        offline=True,
    )
    with pytest.raises(ContractError, match="no cached"):
        api.get_weekly_metagame_share(source="videre", end=END)


def test_format_can_switch_to_pioneer(stats):
    share = stats.get_weekly_metagame_share("Pioneer", DAYS, source="analyzer", end=END)
    names = {row["archetype"] for row in share["sources"]["analyzer"]["archetypes"]}
    assert "Izzet Phoenix" in names
    assert share["format"] == "Pioneer"


def test_weekly_snapshot_uses_mcp_tools(assets_home, monkeypatch):
    templates = discover_templates(ROOT / "packages/render/templates")
    topic = load_topic(ROOT / "topics", "mtg-weekly", templates)
    source = topic.data_sources()["weekly"]

    class FakeMcp:
        def call_tool(self, name, arguments=None):
            return {"tool": name, "format": arguments["format"], "end": arguments["end"]}

    source._client = FakeMcp()
    snapshot = source.get_weekly_snapshot(
        DateWindow(start=date(2026, 12, 25), end=date(2026, 12, 31))
    )
    assert snapshot.source == "mtg-meta-mcp"
    assert snapshot.data["online_only"] is True
    assert set(snapshot.data["tools"]) == {
        "get_weekly_metagame_share",
        "get_archetype_winrate_matrix",
        "get_top8_decks",
        "get_deck_iteration",
        "get_pickup_decklists",
        "get_breakout_cards",
    }


LIVE = pytest.mark.skipif(
    os.environ.get("TSUKAIMA_MTG_META_TEST") != "1",
    reason="set TSUKAIMA_MTG_META_TEST=1",
)


@LIVE
def test_live_standard_week_is_stable_and_cached(assets_home):
    api = weekly.MetaStats("mtg-weekly", assets_dir=str(assets_home), today=date(2027, 1, 1))
    first = api.get_weekly_metagame_share("Standard", DAYS)
    second = api.get_weekly_metagame_share("Standard", DAYS)
    assert first == second
    assert set(first["sources"]) == {"videre", "analyzer"}
    for source in first["sources"].values():
        assert source["sample"]["tabletop"] is False
        assert set(source["sample"]["kinds"]) <= {
            "Challenge",
            "League",
            "Qualifier",
            "Showcase",
            "Championship",
            "Online",
        }
    api.videre.cache.offline = True
    api.analyzer.cache.offline = True
    cached = api.get_weekly_metagame_share("Standard", DAYS)
    assert cached == first
    iteration = api.get_deck_iteration("Standard", DAYS, source="videre")
    row = iteration["sources"]["videre"]["archetypes"][0]
    assert "winrate_splitter" in row and "card_impact" in row


@LIVE
def test_live_mcp_tools_return_json(assets_home):
    templates = discover_templates(ROOT / "packages/render/templates")
    topic = load_topic(ROOT / "topics", "mtg-weekly", templates)
    server = resolve_mcp_servers(topic)["mtg_meta"]
    with McpClient(server) as client:
        share = client.call_tool(
            "get_weekly_metagame_share",
            {"format": "Standard", "days": DAYS, "end": "2027-01-01"},
        )
        iteration = client.call_tool(
            "get_deck_iteration",
            {"format": "Standard", "days": DAYS, "source": "analyzer", "end": "2027-01-01"},
        )
    assert share["sources"]
    assert iteration["sources"]["analyzer"]["archetypes"]
