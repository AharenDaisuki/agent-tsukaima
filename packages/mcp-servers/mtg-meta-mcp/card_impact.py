"""Card Impact via flex-card selection and Bayesian logistic regression.

Source: https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/utils/card-impact.ts
License: MIT. This file is a Python rewrite of that TypeScript module.
"""

from __future__ import annotations

from collections import defaultdict

from constants import (
    AUTO_INCLUDE_THRESHOLD,
    INTERCEPT_PRIOR_VARIANCE,
    MAX_FLEX_FEATURES,
    MIN_OBSERVATIONS,
    PRIOR_VARIANCE,
    VARIANCE_FLOOR,
)
from linalg import from_array
from logistic import fit_logistic_regression
from models import Decklist, Tournament
from names import front_face
from winrate import player_key

BASIC_LANDS = frozenset(
    {
        "Plains",
        "Island",
        "Swamp",
        "Mountain",
        "Forest",
        "Snow-Covered Plains",
        "Snow-Covered Island",
        "Snow-Covered Swamp",
        "Snow-Covered Mountain",
        "Snow-Covered Forest",
        "Wastes",
    }
)


def deck_counts(deck: Decklist) -> dict[str, int]:
    counts: dict[str, int] = {}
    for card in deck.mainboard + deck.sideboard:
        name = front_face(card.name)
        counts[name] = counts.get(name, 0) + card.quantity
    return counts


def extract_training_data(
    tournaments: list[Tournament],
    player_archetypes: dict[str, str],
    archetype_name: str,
    opponent: str | None = None,
) -> list[dict]:
    observations: list[dict] = []
    for tournament in tournaments:
        player_decks: dict[str, dict[str, int]] = {}
        for player_id, player in tournament.players.items():
            if player_archetypes.get(player_key(tournament.id, player_id)) != archetype_name:
                continue
            if not player.decklist_ids:
                continue
            deck = tournament.decklists.get(player.decklist_ids[0])
            if deck is not None:
                player_decks[player_id] = deck_counts(deck)
        for match in tournament.matches:
            if match.is_bye or not match.player2_id or not match.winner_id:
                continue
            arch1 = player_archetypes.get(player_key(tournament.id, match.player1_id))
            arch2 = player_archetypes.get(player_key(tournament.id, match.player2_id))
            if not arch1 or not arch2:
                continue
            target_id = None
            opponent_arch = None
            if arch1 == archetype_name and arch2 != archetype_name:
                target_id = match.player1_id
                opponent_arch = arch2
            elif arch2 == archetype_name and arch1 != archetype_name:
                target_id = match.player2_id
                opponent_arch = arch1
            if target_id is None:
                continue
            if opponent and opponent_arch != opponent:
                continue
            deck = player_decks.get(target_id)
            if deck is None:
                continue
            observations.append(
                {"card_counts": deck, "outcome": 1 if match.winner_id == target_id else 0}
            )
    return observations


def select_flex_features(
    observations: list[dict],
    *,
    max_features: int = MAX_FLEX_FEATURES,
    auto_include_threshold: float = AUTO_INCLUDE_THRESHOLD,
) -> list[dict]:
    card_data: dict[str, list[int]] = defaultdict(list)
    for observation in observations:
        for card in observation["card_counts"]:
            card_data.setdefault(card, [])
    for card, counts in card_data.items():
        for observation in observations:
            counts.append(observation["card_counts"].get(card, 0))
    candidates = []
    for card_name, counts in card_data.items():
        if card_name in BASIC_LANDS:
            continue
        n = len(counts)
        if n < 2:
            continue
        mean = sum(counts) / n
        variance = sum((value - mean) ** 2 for value in counts) / (n - 1)
        if variance < VARIANCE_FLOOR:
            continue
        freq: dict[int, int] = defaultdict(int)
        for value in counts:
            freq[value] += 1
        if max(freq.values()) / n >= auto_include_threshold:
            continue
        candidates.append(
            {
                "card_name": card_name,
                "variance": variance,
                "mean": mean,
                "std": variance**0.5,
                "min": min(counts),
                "max": max(counts),
            }
        )
    candidates.sort(key=lambda item: item["variance"], reverse=True)
    return candidates[:max_features]


def build_design_matrix(observations: list[dict], features: list[dict]) -> tuple:
    n = len(observations)
    p = len(features) + 1
    values: list[float] = []
    outcomes: list[float] = []
    for observation in observations:
        values.append(1.0)
        for feature in features:
            raw = observation["card_counts"].get(feature["card_name"], 0)
            std = feature["std"]
            values.append((raw - feature["mean"]) / std if std > 0 else 0.0)
        outcomes.append(float(observation["outcome"]))
    names = ["intercept", *[feature["card_name"] for feature in features]]
    return from_array(n, p, values), outcomes, names


def analyze_card_impact(
    tournaments: list[Tournament],
    player_archetypes: dict[str, str],
    archetype_name: str,
    *,
    opponent: str | None = None,
    min_observations: int = MIN_OBSERVATIONS,
    max_features: int = MAX_FLEX_FEATURES,
) -> dict:
    observations = extract_training_data(tournaments, player_archetypes, archetype_name, opponent)
    if len(observations) < min_observations:
        return {
            "error": (f"Insufficient data: {len(observations)} matches (need {min_observations})")
        }
    features = select_flex_features(observations, max_features=max_features)
    if not features:
        return {"error": "No flex cards found — all cards have identical counts across decklists"}
    matrix, outcomes, names = build_design_matrix(observations, features)
    regression = fit_logistic_regression(
        matrix,
        outcomes,
        names,
        prior_variance=PRIOR_VARIANCE,
        intercept_prior_variance=INTERCEPT_PRIOR_VARIANCE,
    )
    return {"regression": regression, "features": features}
