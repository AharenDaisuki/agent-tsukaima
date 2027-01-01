"""Fetch and normalize Videre Project tournament events."""

from __future__ import annotations

import urllib.parse
from datetime import date, datetime
from pathlib import Path

from cache import SourceCache
from constants import (
    PAGE_LIMIT,
    PAGE_START_OFFSET,
    SOURCE_VIDERE,
    VIDERE_API,
    VIDERE_KEPT_KINDS,
    VIDERE_NAMESPACE,
)
from fetch import Fetch, default_fetch
from models import CardCount, Decklist, Match, Player, Tournament

from tsukaima.base import ContractError


class VidereSource:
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
            VIDERE_NAMESPACE,
            fetch,
            assets_dir=assets_dir,
            episode_id=episode_id,
            offline=offline,
        )

    def load_window(self, format_name: str, start: date, end: date) -> list[Tournament]:
        events = [
            event
            for event in self._pages("events", format_name, start, end)
            if event.get("kind") in VIDERE_KEPT_KINDS
        ]
        event_ids = {event["id"] for event in events}
        decks = [
            deck
            for deck in self._pages("decks", format_name, start, end)
            if deck.get("event_id") in event_ids and deck.get("event_type") in VIDERE_KEPT_KINDS
        ]
        matches = [
            match
            for match in self._pages("matches", format_name, start, end)
            if match.get("event_id") in event_ids and match.get("event_type") in VIDERE_KEPT_KINDS
        ]
        standings = [
            row
            for row in self._pages("standings", format_name, start, end)
            if row.get("event_id") in event_ids and row.get("event_type") in VIDERE_KEPT_KINDS
        ]
        return [_tournament(event, decks, matches, standings) for event in events]

    def _pages(self, endpoint: str, format_name: str, start: date, end: date) -> list[dict]:
        rows: list[dict] = []
        offset = PAGE_START_OFFSET
        while True:
            query = urllib.parse.urlencode(
                {
                    "min_date": start.isoformat(),
                    "max_date": end.isoformat(),
                    "limit": PAGE_LIMIT,
                    "offset": offset,
                }
            )
            url = f"{VIDERE_API}/{endpoint}/{urllib.parse.quote(format_name)}?{query}"
            key = f"{format_name.lower()}:{endpoint}:{start.isoformat()}:{end.isoformat()}:{offset}"
            payload = self.cache.get_json(key, url)
            data = payload.get("data")
            if not isinstance(data, list):
                raise ContractError(f"Videre {endpoint} response is missing data")
            rows.extend(data)
            meta = payload.get("meta") or {}
            if not meta.get("has_more"):
                break
            next_offset = meta.get("next_offset")
            if next_offset is None:
                break
            offset = int(next_offset)
        return rows


def _tournament(
    event: dict,
    decks: list[dict],
    matches: list[dict],
    standings: list[dict],
) -> Tournament:
    event_id = event["id"]
    event_decks = [deck for deck in decks if deck.get("event_id") == event_id]
    event_standings = [row for row in standings if row.get("event_id") == event_id]
    event_matches = [row for row in matches if row.get("event_id") == event_id]
    decklists: dict[str, Decklist] = {}
    players: dict[str, Player] = {}
    for deck in event_decks:
        player_id = str(deck["player"])
        deck_id = str(deck["id"])
        archetype = deck.get("archetype") or deck.get("deck_name")
        decklists[deck_id] = Decklist(
            id=deck_id,
            player_id=player_id,
            mainboard=_cards(deck.get("mainboard") or []),
            sideboard=_cards(deck.get("sideboard") or []),
            archetype=archetype,
        )
        players[player_id] = Player(
            id=player_id,
            name=player_id,
            decklist_ids=[deck_id],
            archetype=archetype,
        )
    for row in event_standings:
        player_id = str(row["player"])
        player = players.get(player_id) or Player(id=player_id, name=player_id)
        player.rank = row.get("rank")
        player.points = row.get("points")
        player.match_record = row.get("record")
        if row.get("archetype"):
            player.archetype = row["archetype"]
        deck_id = row.get("deck_id")
        if deck_id is not None and str(deck_id) not in player.decklist_ids:
            player.decklist_ids.append(str(deck_id))
        players[player_id] = player
    return Tournament(
        id=f"videre-{event_id}",
        name=str(event.get("name") or event_id),
        date=_parse_date(event.get("date")),
        kind=str(event.get("kind") or ""),
        source=SOURCE_VIDERE,
        tabletop=False,
        players=players,
        decklists=decklists,
        matches=_dedupe_matches(event_matches),
    )


def _cards(entries: list[dict]) -> list[CardCount]:
    merged: dict[str, int] = {}
    for entry in entries:
        name = str(entry.get("name") or entry.get("cardName") or "")
        if not name:
            continue
        merged[name] = merged.get(name, 0) + int(entry.get("quantity") or 0)
    return [CardCount(name, quantity) for name, quantity in merged.items()]


def _dedupe_matches(rows: list[dict]) -> list[Match]:
    seen: set[tuple] = set()
    matches: list[Match] = []
    for row in rows:
        player = str(row.get("player") or "")
        opponent = row.get("opponent")
        is_bye = bool(row.get("isbye")) or not opponent
        if is_bye:
            key = (row.get("event_id"), row.get("round"), player, None)
            if key in seen:
                continue
            seen.add(key)
            matches.append(Match(player1_id=player, player2_id=None, winner_id=player, is_bye=True))
            continue
        opponent_id = str(opponent)
        pair = tuple(sorted((player, opponent_id)))
        key = (row.get("event_id"), row.get("round"), pair)
        if key in seen:
            continue
        seen.add(key)
        result = str(row.get("result") or "")
        record = str(row.get("record") or "")
        winner = None
        if result == "win":
            winner = player
        elif result == "loss":
            winner = opponent_id
        matches.append(
            Match(
                player1_id=player,
                player2_id=opponent_id,
                winner_id=winner,
                result=record or result,
            )
        )
    return matches


def _parse_date(value: object) -> date:
    text = str(value or "")
    if "T" in text:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    return date.fromisoformat(text[:10])
