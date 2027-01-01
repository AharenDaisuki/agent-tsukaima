"""Matchup matrix and archetype win rates.

Source: https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/utils/winrate-calculator.ts
License: MIT. This file is a Python rewrite of that TypeScript module.
"""

from __future__ import annotations

from collections import defaultdict

from constants import INTENTIONAL_DRAW_RESULT, OTHER_ARCHETYPE, PERCENT_SCALE, UNKNOWN_ARCHETYPE
from models import Match, Tournament


def player_key(tournament_id: str, player_id: str) -> str:
    return f"{tournament_id}:{player_id}"


def is_intentional_draw(match: Match) -> bool:
    return match.result == INTENTIONAL_DRAW_RESULT


def build_player_archetypes(
    tournaments: list[Tournament],
    *,
    skip_without_decklist: bool = True,
) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for tournament in tournaments:
        for player_id, player in tournament.players.items():
            if skip_without_decklist and not player.decklist_ids:
                continue
            archetype = player.archetype or UNKNOWN_ARCHETYPE
            for deck_id in player.decklist_ids:
                deck = tournament.decklists.get(deck_id)
                if deck and deck.archetype:
                    archetype = deck.archetype
                    break
            mapping[player_key(tournament.id, player_id)] = archetype
    return mapping


def build_matchup_matrix(
    tournaments: list[Tournament],
    player_archetypes: dict[str, str],
    *,
    exclude_mirrors: bool = True,
) -> dict:
    raw_players: dict[str, set[str]] = defaultdict(set)
    for player_id, archetype in player_archetypes.items():
        raw_players[archetype].add(player_id)
    total_players = len(player_archetypes)
    names = sorted(
        (name for name in raw_players if name != UNKNOWN_ARCHETYPE),
        key=lambda name: (-len(raw_players[name]), name),
    )
    display = list(names)
    if raw_players.get(UNKNOWN_ARCHETYPE):
        display.append(UNKNOWN_ARCHETYPE)
    index = {name: i for i, name in enumerate(display)}
    size = len(display)
    cells = [
        [
            {
                "wins": 0,
                "losses": 0,
                "draws": 0,
                "intentional_draws": 0,
                "total": 0,
                "winrate": None,
            }
            for _ in range(size)
        ]
        for _ in range(size)
    ]
    wins: dict[str, int] = defaultdict(int)
    losses: dict[str, int] = defaultdict(int)
    draws: dict[str, int] = defaultdict(int)
    byes: dict[str, int] = defaultdict(int)
    intentional: dict[str, int] = defaultdict(int)

    for tournament in tournaments:
        for match in tournament.matches:
            if match.is_bye or not match.player2_id:
                raw = player_archetypes.get(player_key(tournament.id, match.player1_id))
                if raw:
                    byes[raw] += 1
                continue
            raw1 = player_archetypes.get(player_key(tournament.id, match.player1_id))
            raw2 = player_archetypes.get(player_key(tournament.id, match.player2_id))
            if not raw1 or not raw2:
                continue
            if is_intentional_draw(match):
                intentional[raw1] += 1
                intentional[raw2] += 1
                if not (exclude_mirrors and raw1 == raw2):
                    i = index.get(raw1)
                    j = index.get(raw2)
                    if i is not None and j is not None:
                        cells[i][j]["intentional_draws"] += 1
                        cells[j][i]["intentional_draws"] += 1
                continue
            if exclude_mirrors and raw1 == raw2:
                continue
            i = index.get(raw1)
            j = index.get(raw2)
            if i is None or j is None:
                continue
            if match.winner_id == match.player1_id:
                cells[i][j]["wins"] += 1
                cells[j][i]["losses"] += 1
                wins[raw1] += 1
                losses[raw2] += 1
            elif match.winner_id == match.player2_id:
                cells[i][j]["losses"] += 1
                cells[j][i]["wins"] += 1
                wins[raw2] += 1
                losses[raw1] += 1
            else:
                cells[i][j]["draws"] += 1
                cells[j][i]["draws"] += 1
                draws[raw1] += 1
                draws[raw2] += 1

    for i in range(size):
        for j in range(size):
            cell = cells[i][j]
            cell["total"] = cell["wins"] + cell["losses"] + cell["draws"]
            cell["winrate"] = cell["wins"] / cell["total"] if cell["total"] else None

    stats = []
    for name in display:
        player_count = len(raw_players.get(name, ()))
        w = wins[name]
        loss = losses[name]
        draw = draws[name]
        total = w + loss + draw
        stats.append(
            {
                "name": name,
                "metagame_share": player_count / total_players if total_players else 0.0,
                "overall_winrate": w / total if total else 0.0,
                "wins": w,
                "losses": loss,
                "draws": draw,
                "total_matches": total,
                "player_count": player_count,
                "byes": byes[name],
                "intentional_draws": intentional[name],
            }
        )
    return {"archetypes": display, "cells": cells, "stats": stats}


def matrix_payload(result: dict, tournaments: list[Tournament]) -> list[dict]:
    rows = []
    names = result["archetypes"]
    stats_by_name = {item["name"]: item for item in result["stats"]}
    for i, name in enumerate(names):
        if name in {OTHER_ARCHETYPE, UNKNOWN_ARCHETYPE}:
            continue
        stats = stats_by_name[name]
        matchups = []
        for j, opponent in enumerate(names):
            cell = result["cells"][i][j]
            if opponent == name:
                continue
            if cell["total"] == 0 and cell["intentional_draws"] == 0:
                continue
            matchups.append(
                {
                    "opponent": opponent,
                    "win_rate_pct": _pct(cell["winrate"]),
                    "matches": cell["total"],
                    "mirror": False,
                }
            )
        mirrors = _mirror_record(tournaments, name)
        if mirrors["matches"]:
            matchups.append(
                {
                    "opponent": name,
                    "win_rate_pct": _pct(mirrors["winrate"]),
                    "matches": mirrors["matches"],
                    "mirror": True,
                }
            )
        rows.append(
            {
                "archetype": name,
                "win_rate_pct": _pct(stats["overall_winrate"] if stats["total_matches"] else None),
                "matches": stats["total_matches"],
                "matchups": matchups,
            }
        )
    return rows


def _mirror_record(tournaments: list[Tournament], archetype: str) -> dict:
    matches = 0
    draws = 0
    for tournament in tournaments:
        archetypes = {
            player_id: player.archetype
            for player_id, player in tournament.players.items()
            if player.archetype
        }
        for match in tournament.matches:
            if match.is_bye or not match.player2_id or is_intentional_draw(match):
                continue
            left = archetypes.get(match.player1_id)
            right = archetypes.get(match.player2_id)
            if left != archetype or right != archetype:
                continue
            matches += 1
            if match.winner_id is None:
                draws += 1
    decided = matches
    wins = matches / 2 if decided else 0
    return {
        "matches": matches,
        "winrate": (wins / decided) if decided else None,
        "draws": draws,
    }


def _pct(value: float | None) -> float:
    if value is None:
        return 0.0
    return round(value * PERCENT_SCALE, 2)
