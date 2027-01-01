"""Winrate Splitter and Auto-Scan.

Sources:
- https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/utils/winrate-splitter.ts
- https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/utils/statistical-splitter.ts
License: MIT. This file is a Python rewrite of those TypeScript modules.
"""

from __future__ import annotations

from collections import defaultdict

from constants import (
    AUTO_INCLUDE_THRESHOLD,
    BINARY_COPY_THRESHOLD,
    MIN_EFFECT_SIZE,
    MIN_GROUP_SIZE,
    PERCENT_SCALE,
    WINRATE_FALLBACK,
)
from models import Tournament
from names import front_face
from stats_fns import benjamini_hochberg, fisher_exact_test, significance_level
from winrate import build_matchup_matrix, player_key


def count_card_copies(
    tournaments: list[Tournament],
    player_archetypes: dict[str, str],
    archetype_name: str,
    card_name: str,
) -> dict[str, int]:
    copies: dict[str, int] = {}
    target = front_face(card_name)
    for tournament in tournaments:
        for player_id, player in tournament.players.items():
            key = player_key(tournament.id, player_id)
            if player_archetypes.get(key) != archetype_name:
                continue
            if not player.decklist_ids:
                continue
            deck = tournament.decklists.get(player.decklist_ids[0])
            if deck is None:
                continue
            total = 0
            for card in deck.mainboard + deck.sideboard:
                if front_face(card.name) == target:
                    total += card.quantity
            copies[key] = total
    return copies


def split_by_card(
    tournaments: list[Tournament],
    player_archetypes: dict[str, str],
    archetype_name: str,
    card_name: str,
    mode: str = "binary",
    *,
    threshold: int = BINARY_COPY_THRESHOLD,
) -> dict:
    player_copies = count_card_copies(tournaments, player_archetypes, archetype_name, card_name)
    baseline = build_matchup_matrix(tournaments, player_archetypes, exclude_mirrors=True)
    opponents = [name for name in baseline["archetypes"] if name != archetype_name]
    baseline_row = _extract_row(
        tournaments,
        player_archetypes,
        archetype_name,
        opponents,
        len(player_copies),
        baseline,
    )
    baseline_row["label"] = "All"
    groups = _groups(player_copies, mode, threshold)
    group_rows = []
    for group in groups:
        filtered = _filter_map(player_archetypes, archetype_name, group["player_ids"])
        row = _extract_row(
            tournaments,
            filtered,
            archetype_name,
            opponents,
            len(group["player_ids"]),
        )
        row["label"] = group["label"]
        group_rows.append(row)
    return {
        "card_name": card_name,
        "mode": mode,
        "opponents": opponents,
        "baseline_row": baseline_row,
        "group_rows": group_rows,
    }


def auto_scan_cards(
    tournaments: list[Tournament],
    player_archetypes: dict[str, str],
    archetype_name: str,
    card_names: list[str],
    mode: str = "binary",
    *,
    min_group_size: int = MIN_GROUP_SIZE,
    threshold: int = BINARY_COPY_THRESHOLD,
    auto_include_threshold: float = AUTO_INCLUDE_THRESHOLD,
    min_effect_size: float = MIN_EFFECT_SIZE,
) -> list[dict]:
    pairs: list[dict] = []
    for card_name in card_names:
        if auto_include_threshold < 1:
            copies = count_card_copies(tournaments, player_archetypes, archetype_name, card_name)
            n = len(copies)
            if n:
                freq: dict[int, int] = defaultdict(int)
                for value in copies.values():
                    freq[value] += 1
                if max(freq.values()) / n >= auto_include_threshold:
                    continue
        split = split_by_card(
            tournaments,
            player_archetypes,
            archetype_name,
            card_name,
            mode,
            threshold=threshold,
        )
        eligible = [row for row in split["group_rows"] if row["total_matches"] >= min_group_size]
        if len(eligible) < 2:
            continue
        best_wr = -1.0
        worst_wr = 2.0
        best_label = ""
        worst_label = ""
        for row in eligible:
            winrate = (
                row["overall_winrate"] if row["overall_winrate"] is not None else WINRATE_FALLBACK
            )
            if winrate > best_wr:
                best_wr = winrate
                best_label = row["label"]
            if winrate < worst_wr:
                worst_wr = winrate
                worst_label = row["label"]
        total_matches = sum(row["total_matches"] for row in eligible)
        for i, row_a in enumerate(eligible):
            for row_b in eligible[i + 1 :]:
                wr_a = (
                    row_a["overall_winrate"]
                    if row_a["overall_winrate"] is not None
                    else WINRATE_FALLBACK
                )
                wr_b = (
                    row_b["overall_winrate"]
                    if row_b["overall_winrate"] is not None
                    else WINRATE_FALLBACK
                )
                higher, lower = (row_a, row_b) if wr_a >= wr_b else (row_b, row_a)
                effect = (
                    higher["overall_winrate"]
                    if higher["overall_winrate"] is not None
                    else WINRATE_FALLBACK
                ) - (
                    lower["overall_winrate"]
                    if lower["overall_winrate"] is not None
                    else WINRATE_FALLBACK
                )
                if effect < min_effect_size:
                    continue
                raw_p = fisher_exact_test(
                    higher["total_wins"],
                    higher["total_losses"],
                    lower["total_wins"],
                    lower["total_losses"],
                )
                pairs.append(
                    {
                        "card_name": card_name,
                        "group_a": higher["label"],
                        "group_b": lower["label"],
                        "effect_size": effect,
                        "raw_p": raw_p,
                        "min_n": min(higher["total_matches"], lower["total_matches"]),
                        "total_matches": total_matches,
                        "is_best_worst": higher["label"] == best_label
                        and lower["label"] == worst_label,
                    }
                )
    if not pairs:
        return []
    adjusted = benjamini_hochberg([pair["raw_p"] for pair in pairs])
    for pair, adj in zip(pairs, adjusted, strict=True):
        pair["adjusted_p"] = adj
        pair["level"] = significance_level(adj)
    by_card: dict[str, list[dict]] = defaultdict(list)
    for pair in pairs:
        by_card[pair["card_name"]].append(pair)
    results = []
    for card_name, card_pairs in by_card.items():
        primary = next((pair for pair in card_pairs if pair["is_best_worst"]), None)
        if primary is None:
            primary = min(card_pairs, key=lambda pair: pair["adjusted_p"])
        extras = [
            {
                "group_a": pair["group_a"],
                "group_b": pair["group_b"],
                "effect_size": pair["effect_size"],
                "raw_p": pair["raw_p"],
                "adjusted_p": pair["adjusted_p"],
                "level": pair["level"],
                "min_n": pair["min_n"],
            }
            for pair in sorted(
                (pair for pair in card_pairs if pair is not primary),
                key=lambda pair: pair["adjusted_p"],
            )
        ]
        results.append(
            {
                "card": card_name,
                "effect_size": primary["effect_size"],
                "effect_pct": round(primary["effect_size"] * PERCENT_SCALE, 2),
                "raw_p": primary["raw_p"],
                "adjusted_p": primary["adjusted_p"],
                "level": primary["level"],
                "best_group": primary["group_a"],
                "worst_group": primary["group_b"],
                "total_matches": primary["total_matches"],
                "min_group_size": primary["min_n"],
                "extra_pairs": extras,
            }
        )
    results.sort(key=lambda item: item["adjusted_p"])
    return results


def archetype_card_names(
    tournaments: list[Tournament],
    player_archetypes: dict[str, str],
    archetype_name: str,
) -> list[str]:
    names: set[str] = set()
    for tournament in tournaments:
        for player_id, player in tournament.players.items():
            if player_archetypes.get(player_key(tournament.id, player_id)) != archetype_name:
                continue
            if not player.decklist_ids:
                continue
            deck = tournament.decklists.get(player.decklist_ids[0])
            if deck is None:
                continue
            for card in deck.mainboard + deck.sideboard:
                names.add(front_face(card.name))
    return sorted(names)


def _groups(player_copies: dict[str, int], mode: str, threshold: int) -> list[dict]:
    groups: list[dict] = []
    if mode == "binary":
        above = {pid for pid, copies in player_copies.items() if copies >= threshold}
        below = {pid for pid, copies in player_copies.items() if copies < threshold}
        max_copies = max(player_copies.values()) if player_copies else 0
        above_label = f"{threshold}+ copies" if max_copies > threshold else f"{threshold} copies"
        if above:
            groups.append({"label": above_label, "player_ids": above})
        if below:
            label = "0 copies" if threshold == 1 else f"< {threshold} copies"
            groups.append({"label": label, "player_ids": below})
        return groups
    by_count: dict[int, set[str]] = defaultdict(set)
    for pid, copies in player_copies.items():
        by_count[copies].add(pid)
    sorted_counts = sorted(by_count)
    if mode == "cumulative":
        if 0 in by_count and by_count[0]:
            groups.append({"label": "0 copies", "player_ids": set(by_count[0])})
        for count in sorted_counts[1:]:
            at_or_above = {pid for pid, copies in player_copies.items() if copies >= count}
            if at_or_above:
                unit = "copy" if count == 1 else "copies"
                groups.append({"label": f"≥ {count} {unit}", "player_ids": at_or_above})
        return groups
    for count in sorted_counts:
        label = "1 copy" if count == 1 else f"{count} copies"
        groups.append({"label": label, "player_ids": set(by_count[count])})
    return groups


def _filter_map(
    full_map: dict[str, str], archetype_name: str, included: set[str]
) -> dict[str, str]:
    filtered: dict[str, str] = {}
    for player_id, archetype in full_map.items():
        if archetype == archetype_name:
            if player_id in included:
                filtered[player_id] = archetype
        else:
            filtered[player_id] = archetype
    return filtered


def _extract_row(
    tournaments: list[Tournament],
    player_archetypes: dict[str, str],
    archetype_name: str,
    opponents: list[str],
    player_count: int,
    prebuilt: dict | None = None,
) -> dict:
    built = prebuilt or build_matchup_matrix(tournaments, player_archetypes, exclude_mirrors=True)
    names = built["archetypes"]
    idx = names.index(archetype_name) if archetype_name in names else -1
    cells = {}
    total_wins = 0
    total_losses = 0
    total_draws = 0
    if idx != -1:
        named = {opponent for opponent in opponents if opponent != "Other"}
        for opponent in opponents:
            if opponent == "Other":
                wins = losses = draws = intentional = total = 0
                for j, name in enumerate(names):
                    if j == idx or name in named:
                        continue
                    cell = built["cells"][idx][j]
                    wins += cell["wins"]
                    losses += cell["losses"]
                    draws += cell["draws"]
                    intentional += cell["intentional_draws"]
                    total += cell["total"]
                if total > 0:
                    cells[opponent] = {
                        "wins": wins,
                        "losses": losses,
                        "draws": draws,
                        "intentional_draws": intentional,
                        "total": total,
                        "winrate": wins / total,
                    }
            else:
                if opponent in names:
                    o_idx = names.index(opponent)
                    if o_idx != idx:
                        cells[opponent] = built["cells"][idx][o_idx]
        stats = next((item for item in built["stats"] if item["name"] == archetype_name), None)
        if stats:
            total_wins = stats["wins"]
            total_losses = stats["losses"]
            total_draws = stats["draws"]
    total_matches = total_wins + total_losses + total_draws
    return {
        "label": "",
        "cells": cells,
        "overall_winrate": total_wins / total_matches if total_matches else None,
        "total_matches": total_matches,
        "total_wins": total_wins,
        "total_losses": total_losses,
        "player_count": player_count,
    }
