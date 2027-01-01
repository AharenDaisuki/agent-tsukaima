"""Weekly statistics tools over Videre and analyzer tournament data."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from analyzer import AnalyzerSource
from card_impact import analyze_card_impact
from constants import (
    BREAKOUT_CARD_COUNT,
    DEFAULT_DAYS,
    DEFAULT_FORMAT,
    KEY_CARD_COUNT,
    LEAGUE_SAMPLE_NOTE,
    MAIN_ARCHETYPE_COUNT,
    OTHER_ARCHETYPE,
    PERCENT_SCALE,
    PICKUP_DECK_COUNT,
    PICKUP_MAX_SHARE_PCT,
    SOURCE_VIDERE,
    SOURCES,
    TOP8_SIZE,
    UNKNOWN_ARCHETYPE,
)
from fetch import Fetch, default_fetch
from models import Tournament
from names import front_face
from splitter import archetype_card_names, auto_scan_cards
from videre import VidereSource
from winrate import build_matchup_matrix, build_player_archetypes, matrix_payload

from tsukaima.base import ContractError


class MetaStats:
    def __init__(
        self,
        topic_id: str,
        *,
        default_format: str = DEFAULT_FORMAT,
        fetch: Fetch = default_fetch,
        assets_dir: str | Path | None = None,
        episode_id: str = "weekly",
        today: date | None = None,
        offline: bool = False,
    ):
        if not topic_id:
            raise ContractError("mtg-meta-mcp needs topic_id in its config")
        self.topic_id = topic_id
        self.default_format = default_format
        self.today = today
        self.videre = VidereSource(
            topic_id,
            fetch=fetch,
            assets_dir=assets_dir,
            episode_id=episode_id,
            offline=offline,
        )
        self.analyzer = AnalyzerSource(
            topic_id,
            fetch=fetch,
            assets_dir=assets_dir,
            episode_id=episode_id,
            offline=offline,
        )

    def get_weekly_metagame_share(
        self,
        format: str | None = None,
        days: int = DEFAULT_DAYS,
        source: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        return self._by_source(format, days, source, end, self._share)

    def get_archetype_winrate_matrix(
        self,
        format: str | None = None,
        days: int = DEFAULT_DAYS,
        source: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        return self._by_source(format, days, source, end, self._matrix)

    def get_top8_decks(
        self,
        format: str | None = None,
        days: int = DEFAULT_DAYS,
        source: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        return self._by_source(format, days, source, end, self._top8)

    def get_deck_iteration(
        self,
        format: str | None = None,
        days: int = DEFAULT_DAYS,
        source: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        return self._by_source(format, days, source, end, self._iteration)

    def get_pickup_decklists(
        self,
        format: str | None = None,
        days: int = DEFAULT_DAYS,
        source: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        return self._by_source(format, days, source, end, self._pickup)

    def get_breakout_cards(
        self,
        format: str | None = None,
        days: int = DEFAULT_DAYS,
        source: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        return self._by_source(format, days, source, end, self._breakout)

    def _by_source(
        self,
        format_name: str | None,
        days: int,
        source: str | None,
        end: str | None,
        builder,
    ) -> dict:
        chosen = _format_name(format_name or self.default_format)
        window = _window(days, _end_date(end, self.today))
        previous = _previous(window)
        names = _sources(source)
        results = {}
        errors = {}
        for name in names:
            try:
                current = self._load(name, chosen, window)
                prior = self._load(name, chosen, previous)
                results[name] = builder(current, prior, window)
            except Exception as exc:
                if source is not None:
                    raise
                errors[name] = str(exc)
        if not results:
            raise ContractError("; ".join(f"{name}: {message}" for name, message in errors.items()))
        payload = {
            "format": chosen,
            "days": days,
            "window": {"start": window[0].isoformat(), "end": window[1].isoformat()},
            "online_only": True,
            "sources": results,
        }
        if errors:
            payload["errors"] = errors
        return payload

    def _load(self, source: str, format_name: str, window: tuple[date, date]) -> list[Tournament]:
        start, end = window
        if source == SOURCE_VIDERE:
            return self.videre.load_window(format_name, start, end)
        return self.analyzer.load_window(format_name, start, end)

    def _share(self, current: list[Tournament], prior: list[Tournament], window) -> dict:
        current_share = _shares(current)
        prior_share = _shares(prior)
        rows = []
        for archetype, item in current_share.items():
            previous = prior_share.get(archetype, {}).get("share_pct", 0.0)
            rows.append(
                {
                    "archetype": archetype,
                    "share_pct": item["share_pct"],
                    "delta_pct": round(item["share_pct"] - previous, 2),
                    "players": item["players"],
                    "events": item["events"],
                }
            )
        rows.sort(key=lambda row: (-row["share_pct"], row["archetype"]))
        return {
            "sample": _sample(current),
            "archetypes": rows,
        }

    def _matrix(self, current: list[Tournament], prior: list[Tournament], window) -> dict:
        mapping = build_player_archetypes(current)
        built = build_matchup_matrix(current, mapping, exclude_mirrors=True)
        return {"sample": _sample(current), "archetypes": matrix_payload(built, current)}

    def _top8(self, current: list[Tournament], prior: list[Tournament], window) -> dict:
        decks = []
        for tournament in current:
            if tournament.kind == "League":
                continue
            ranked = [
                player
                for player in tournament.players.values()
                if player.rank is not None and 1 <= player.rank <= TOP8_SIZE
            ]
            ranked.sort(key=lambda player: player.rank or TOP8_SIZE)
            for player in ranked:
                decks.append(
                    {
                        "rank": player.rank,
                        "archetype": player.archetype or OTHER_ARCHETYPE,
                        "event": tournament.name,
                        "player": player.name,
                        "date": tournament.date.isoformat(),
                    }
                )
        return {"sample": _sample(current), "decks": decks}

    def _iteration(self, current: list[Tournament], prior: list[Tournament], window) -> dict:
        mapping = build_player_archetypes(current)
        shares = _shares(current)
        main = [
            name
            for name, _ in sorted(shares.items(), key=lambda item: (-item[1]["share_pct"], item[0]))
            if name not in {OTHER_ARCHETYPE, UNKNOWN_ARCHETYPE}
        ][:MAIN_ARCHETYPE_COUNT]
        rows = []
        for archetype in main:
            cards = archetype_card_names(current, mapping, archetype)
            splitter = auto_scan_cards(current, mapping, archetype, cards)
            impact = analyze_card_impact(current, mapping, archetype)
            rows.append(
                {
                    "archetype": archetype,
                    "winrate_splitter": splitter,
                    "card_impact": impact,
                }
            )
        return {"sample": _sample(current), "archetypes": rows}

    def _pickup(self, current: list[Tournament], prior: list[Tournament], window) -> dict:
        shares = _shares(current)
        found = []
        for tournament in current:
            if tournament.kind == "League":
                continue
            for player in tournament.players.values():
                if player.rank is None or player.rank > TOP8_SIZE:
                    continue
                archetype = player.archetype or OTHER_ARCHETYPE
                share = shares.get(archetype, {}).get("share_pct", 0.0)
                if share > PICKUP_MAX_SHARE_PCT:
                    continue
                deck = None
                if player.decklist_ids:
                    deck = tournament.decklists.get(player.decklist_ids[0])
                found.append(
                    {
                        "archetype": archetype,
                        "finish": f"{tournament.name} #{player.rank}",
                        "share_pct": share,
                        "key_cards": _key_cards(deck),
                        "player": player.name,
                    }
                )
        found.sort(key=lambda item: (item["share_pct"], item["finish"]))
        return {"sample": _sample(current), "decks": found[:PICKUP_DECK_COUNT]}

    def _breakout(self, current: list[Tournament], prior: list[Tournament], window) -> dict:
        current_rates = _card_rates(current)
        prior_rates = _card_rates(prior)
        rows = []
        for (card, archetype), rate in current_rates.items():
            previous = prior_rates.get((card, archetype), 0.0)
            delta = rate - previous
            if delta <= 0:
                continue
            rows.append(
                {
                    "card": card,
                    "archetype": archetype,
                    "play_rate_pct": round(rate, 2),
                    "delta_pct": round(delta, 2),
                }
            )
        rows.sort(key=lambda item: (-item["delta_pct"], item["card"]))
        return {"sample": _sample(current), "cards": rows[:BREAKOUT_CARD_COUNT]}


def _format_name(value: str) -> str:
    text = value.strip()
    if not text:
        raise ContractError("format must not be empty")
    return text[:1].upper() + text[1:]


def _end_date(end: str | None, today: date | None) -> date | None:
    if end:
        return date.fromisoformat(end)
    return today


def _window(days: int, today: date | None) -> tuple[date, date]:
    if days < 1:
        raise ContractError("days must be at least 1")
    end = today or date.today()
    start = end - timedelta(days=days - 1)
    return start, end


def _previous(window: tuple[date, date]) -> tuple[date, date]:
    start, end = window
    length = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=length - 1)
    return prev_start, prev_end


def _sources(source: str | None) -> tuple[str, ...]:
    if source is None:
        return SOURCES
    if source not in SOURCES:
        raise ContractError(f"unknown source {source!r}")
    return (source,)


def _shares(tournaments: list[Tournament]) -> dict[str, dict[str, float | int]]:
    counts: dict[str, int] = defaultdict(int)
    events: dict[str, set[str]] = defaultdict(set)
    total = 0
    for tournament in tournaments:
        for player in tournament.players.values():
            if not player.decklist_ids:
                continue
            archetype = player.archetype or OTHER_ARCHETYPE
            counts[archetype] += 1
            events[archetype].add(tournament.id)
            total += 1
    shares = {}
    for archetype, count in counts.items():
        shares[archetype] = {
            "players": count,
            "events": len(events[archetype]),
            "share_pct": round((count / total) * PERCENT_SCALE, 2) if total else 0.0,
        }
    return shares


def _sample(tournaments: list[Tournament]) -> dict[str, Any]:
    kinds = sorted({tournament.kind for tournament in tournaments})
    note = LEAGUE_SAMPLE_NOTE if "League" in kinds else None
    return {
        "events": len(tournaments),
        "kinds": kinds,
        "league_sample_note": note,
        "tabletop": any(tournament.tabletop for tournament in tournaments),
    }


def _card_rates(tournaments: list[Tournament]) -> dict[tuple[str, str], float]:
    decks_by_arch: dict[str, int] = defaultdict(int)
    cards: dict[tuple[str, str], int] = defaultdict(int)
    for tournament in tournaments:
        for player in tournament.players.values():
            if not player.decklist_ids:
                continue
            deck = tournament.decklists.get(player.decklist_ids[0])
            if deck is None:
                continue
            archetype = player.archetype or deck.archetype or OTHER_ARCHETYPE
            decks_by_arch[archetype] += 1
            seen = {front_face(card.name) for card in deck.mainboard + deck.sideboard}
            for card in seen:
                cards[(card, archetype)] += 1
    rates = {}
    for (card, archetype), count in cards.items():
        total = decks_by_arch[archetype]
        rates[(card, archetype)] = (count / total) * PERCENT_SCALE if total else 0.0
    return rates


def _key_cards(deck) -> list[str]:
    if deck is None:
        return []
    ranked = sorted(
        deck.mainboard,
        key=lambda card: (-card.quantity, card.name),
    )
    names = []
    for card in ranked:
        name = front_face(card.name)
        if name not in names:
            names.append(name)
        if len(names) >= KEY_CARD_COUNT:
            break
    return names
