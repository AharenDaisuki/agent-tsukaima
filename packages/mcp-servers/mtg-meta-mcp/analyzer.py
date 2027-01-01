"""Fetch and normalize mtg-meta-analyzer public JSON."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from cache import SourceCache
from classify import classify_deck
from constants import (
    ANALYZER_NAMESPACE,
    ANALYZER_RAW,
    OFFLINE_ANALYZER_SOURCES,
    ONLINE_ANALYZER_SOURCES,
    SOURCE_ANALYZER,
)
from fetch import Fetch, default_fetch
from models import CardCount, Decklist, Match, Player, Tournament
from yaml_lite import parse_archetype_yaml


class AnalyzerSource:
    def __init__(
        self,
        topic_id: str,
        *,
        fetch: Fetch = default_fetch,
        assets_dir: str | Path | None = None,
        episode_id: str = "weekly",
        offline: bool = False,
    ):
        self.cache = SourceCache(
            topic_id,
            ANALYZER_NAMESPACE,
            fetch,
            assets_dir=assets_dir,
            episode_id=episode_id,
            offline=offline,
        )

    def load_window(self, format_name: str, start: date, end: date) -> list[Tournament]:
        slug = format_name.lower()
        index_url = f"{ANALYZER_RAW}/data/{slug}/index.json"
        index = self.cache.get_json(f"{slug}:index", index_url)
        if not isinstance(index, list):
            raise ValueError("analyzer index must be a list")
        yaml_url = f"{ANALYZER_RAW}/data/archetypes/{slug}.yaml"
        archetypes = parse_archetype_yaml(self.cache.get_text(f"{slug}:archetypes", yaml_url))
        tournaments = []
        for entry in index:
            event_date = date.fromisoformat(str(entry["date"]))
            if event_date < start or event_date > end:
                continue
            path = str(entry["path"])
            url = f"{ANALYZER_RAW}/data/{slug}/{path}"
            payload = self.cache.get_json(f"{slug}:event:{entry['id']}", url)
            if _online(entry):
                tournaments.append(_tournament(payload, archetypes))
        return tournaments


def _online(entry: dict) -> bool:
    source = str(entry.get("source") or "")
    if source in OFFLINE_ANALYZER_SOURCES:
        return False
    if entry.get("tabletop") is False:
        return True
    return source in ONLINE_ANALYZER_SOURCES


def _tournament(payload: dict, archetypes: list[dict]) -> Tournament:
    meta = payload.get("meta") or {}
    players: dict[str, Player] = {}
    for player_id, raw in (payload.get("players") or {}).items():
        players[str(player_id)] = Player(
            id=str(player_id),
            name=str(raw.get("name") or player_id),
            rank=raw.get("rank"),
            points=raw.get("points"),
            match_record=raw.get("matchRecord"),
            decklist_ids=[str(item) for item in raw.get("decklistIds") or []],
        )
    decklists: dict[str, Decklist] = {}
    for deck_id, raw in (payload.get("decklists") or {}).items():
        deck = Decklist(
            id=str(deck_id),
            player_id=str(raw.get("playerId") or ""),
            mainboard=_cards(raw.get("mainboard") or []),
            sideboard=_cards(raw.get("sideboard") or []),
        )
        deck.archetype = classify_deck(deck, archetypes)
        decklists[str(deck_id)] = deck
        player = players.get(deck.player_id)
        if player is not None:
            player.archetype = deck.archetype
    matches: list[Match] = []
    for round_data in (payload.get("rounds") or {}).values():
        for raw in round_data.get("matches") or []:
            player2 = raw.get("player2Id")
            matches.append(
                Match(
                    player1_id=str(raw.get("player1Id") or ""),
                    player2_id=str(player2) if player2 else None,
                    winner_id=str(raw["winnerId"]) if raw.get("winnerId") else None,
                    result=raw.get("result"),
                    is_bye=not player2,
                )
            )
    return Tournament(
        id=str(meta.get("id") or ""),
        name=str(meta.get("name") or meta.get("id") or ""),
        date=date.fromisoformat(str(meta.get("date"))),
        kind=_kind_from_name(str(meta.get("name") or "")),
        source=SOURCE_ANALYZER,
        tabletop=bool(meta.get("tabletop")),
        players=players,
        decklists=decklists,
        matches=matches,
    )


def _cards(entries: list[dict]) -> list[CardCount]:
    return [
        CardCount(str(entry.get("cardName") or ""), int(entry.get("quantity") or 0))
        for entry in entries
        if entry.get("cardName")
    ]


def _kind_from_name(name: str) -> str:
    lowered = name.lower()
    if "league" in lowered:
        return "League"
    if "showcase qualifier" in lowered:
        return "Showcase"
    if "championship" in lowered:
        return "Championship"
    if "qualifier" in lowered or "last chance" in lowered:
        return "Qualifier"
    if "challenge" in lowered:
        return "Challenge"
    return "Online"
