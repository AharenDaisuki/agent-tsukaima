"""Turn MTGWeekly analysis fields into visuals for its templates."""

from __future__ import annotations

import re

from tsukaima.base import ContractError
from tsukaima.bindings import BindingContext, DraftVisual, VisualCandidate

MAX_BAR_ROWS = 6
KEEP_BEFORE_OTHER = 5
MATRIX_MAX_DECKS = 8
SCATTER_MAX_DECKS = 8
SPOTLIGHT_MAX_CARDS = 4
EXCLUDED_ARCHETYPES = frozenset({"Unknown", "Other"})
SLUG_PATTERN = re.compile(r"[^A-Za-z0-9]+")
CELL_ID_SEPARATOR = "--vs--"


def slug(name: str) -> str:
    text = SLUG_PATTERN.sub("-", name).strip("-").lower()
    return text or "item"


def _entity_id(ctx: BindingContext, kind: str, name: str) -> str:
    try:
        return ctx.entity(kind, name).id
    except ContractError:
        return slug(name)


def _cell_id(row_id: str, opponent_id: str) -> str:
    return f"{row_id}{CELL_ID_SEPARATOR}{opponent_id}"


def _previous_share(row: dict) -> float:
    if "previous_share_pct" in row:
        return float(row["previous_share_pct"])
    return max(0.0, float(row["share_pct"]) - float(row["delta_pct"]))


def _ranked_share(rows: list[dict]) -> list[dict]:
    ranked = sorted(rows, key=lambda row: (-row["share_pct"], row["archetype"]))
    previous = sorted(rows, key=lambda row: (-_previous_share(row), row["archetype"]))
    previous_rank = {row["archetype"]: index + 1 for index, row in enumerate(previous)}
    filled = []
    for index, row in enumerate(ranked):
        item = dict(row)
        item["previous_share_pct"] = round(_previous_share(row), 2)
        item["previous_rank"] = int(row.get("previous_rank") or previous_rank[row["archetype"]])
        item["rank"] = index + 1
        filled.append(item)
    return filled


def _bar_rows(ctx: BindingContext, rows: list[dict]) -> list[dict]:
    ranked = _ranked_share(rows)
    visible = ranked[:MAX_BAR_ROWS]
    if len(ranked) > MAX_BAR_ROWS:
        kept = ranked[:KEEP_BEFORE_OTHER]
        rest = ranked[KEEP_BEFORE_OTHER:]
        other_share = round(sum(row["share_pct"] for row in rest), 2)
        other_delta = round(sum(row["delta_pct"] for row in rest), 2)
        visible = [
            *kept,
            {
                "id": "other",
                "archetype": "Other",
                "share_pct": other_share,
                "delta_pct": other_delta,
                "previous_share_pct": round(sum(row["previous_share_pct"] for row in rest), 2),
                "previous_rank": KEEP_BEFORE_OTHER + 1,
                "rank": KEEP_BEFORE_OTHER + 1,
            },
        ]
    for row in visible:
        row["id"] = row.get("id") or _entity_id(ctx, "ARCHETYPE", row["archetype"])
    return visible


def top8(ctx: BindingContext) -> list[VisualCandidate]:
    decks = sorted(ctx.fields["top8_decks"], key=lambda row: row["rank"])
    rows = []
    for deck in decks:
        rows.append(
            {
                "id": _entity_id(ctx, "ARCHETYPE", deck["archetype"]),
                "rank": deck["rank"],
                "archetype": deck["archetype"],
                "event": deck["event"],
            }
        )
    visual = DraftVisual(
        kind="chart",
        caption="Top 8",
        data={"subtitle": "Online events this week", "rows": rows},
    )
    return [VisualCandidate(id="top8", visuals=[visual])]


def meta_share(ctx: BindingContext) -> list[VisualCandidate]:
    rows = _bar_rows(ctx, ctx.fields["meta_share"])
    leader = rows[0]["archetype"] if rows else "The field"
    visual = DraftVisual(
        kind="chart",
        caption=f"{leader} leads the online field",
        data={"subtitle": "Share of online Standard events, in percentage points", "rows": rows},
    )
    return [VisualCandidate(id="share", visuals=[visual])]


def meta_share_scatter(ctx: BindingContext) -> list[VisualCandidate]:
    wins = {row["archetype"]: row for row in ctx.fields["winrate_matrix"]}
    points = []
    for row in _ranked_share(ctx.fields["meta_share"]):
        name = row["archetype"]
        if name in EXCLUDED_ARCHETYPES or name not in wins:
            continue
        match = wins[name]
        points.append(
            {
                "id": _entity_id(ctx, "ARCHETYPE", name),
                "archetype": name,
                "share_pct": row["share_pct"],
                "win_rate_pct": match["win_rate_pct"],
                "matches": match["matches"],
            }
        )
        if len(points) >= SCATTER_MAX_DECKS:
            break
    visual = DraftVisual(
        kind="chart",
        caption="Share versus win rate",
        data={"subtitle": "Online events; bubble size is match count", "points": points},
    )
    return [VisualCandidate(id="scatter", visuals=[visual])]


def winrate_table(ctx: BindingContext) -> list[VisualCandidate]:
    rows = []
    ranked = sorted(
        ctx.fields["winrate_matrix"],
        key=lambda row: (-row["matches"], row["archetype"]),
    )
    for row in ranked[:MATRIX_MAX_DECKS]:
        rows.append(
            {
                "id": _entity_id(ctx, "ARCHETYPE", row["archetype"]),
                "archetype": row["archetype"],
                "win_rate_pct": row["win_rate_pct"],
                "matches": row["matches"],
            }
        )
    visual = DraftVisual(
        kind="chart",
        caption="Win rates around 50%",
        data={"subtitle": "Online match win rate", "rows": rows},
    )
    return [VisualCandidate(id="winrates", visuals=[visual])]


def matchup_matrix(ctx: BindingContext) -> list[VisualCandidate]:
    ranked = sorted(
        ctx.fields["winrate_matrix"],
        key=lambda row: (-row["matches"], row["archetype"]),
    )[:MATRIX_MAX_DECKS]
    names = [row["archetype"] for row in ranked]
    decks = []
    for row in ranked:
        cells = []
        row_id = _entity_id(ctx, "ARCHETYPE", row["archetype"])
        by_opponent = {item["opponent"]: item for item in row["matchups"]}
        for opponent in names:
            opponent_id = _entity_id(ctx, "ARCHETYPE", opponent)
            cell_id = _cell_id(row_id, opponent_id)
            if opponent == row["archetype"]:
                cells.append({"id": cell_id, "opponent": opponent, "mirror": True})
                continue
            hit = by_opponent.get(opponent)
            if hit is None:
                cells.append({"id": cell_id, "opponent": opponent, "mirror": False})
                continue
            cells.append(
                {
                    "id": cell_id,
                    "opponent": opponent,
                    "mirror": False,
                    "win_rate_pct": hit["win_rate_pct"],
                    "matches": hit["matches"],
                }
            )
        decks.append(
            {
                "id": row_id,
                "archetype": row["archetype"],
                "win_rate_pct": row["win_rate_pct"],
                "matches": row["matches"],
                "cells": cells,
            }
        )
    visual = DraftVisual(
        kind="chart",
        caption="Matchup matrix",
        data={"subtitle": "Online events; faded cells have fewer than 20 matches", "decks": decks},
    )
    return [VisualCandidate(id="matrix", visuals=[visual])]


def deck_iteration(ctx: BindingContext) -> list[VisualCandidate]:
    item = ctx.fields["deck_iteration"][0]
    impact = item["card_impact"]
    insufficient = bool(item.get("insufficient")) or bool(impact.get("error"))
    visual = DraftVisual(
        kind="chart",
        caption=item["archetype"],
        data={
            "id": _entity_id(ctx, "ARCHETYPE", item["archetype"]),
            "summary": item["summary"],
            "insufficient": insufficient,
            "note": impact.get("error")
            or "These splits are signals from online events, not a conclusion.",
            "splitter": item["winrate_splitter"][:4],
            "impact": (impact.get("coefficients") or [])[:4],
        },
    )
    return [VisualCandidate(id="iteration", visuals=[visual])]


def pickup_decklists(ctx: BindingContext) -> list[VisualCandidate]:
    candidates = []
    for deck in ctx.fields["pickup_decklists"]:
        cards = deck["key_cards"][:SPOTLIGHT_MAX_CARDS]
        visuals = [
            DraftVisual(
                kind="chart",
                caption=deck["archetype"],
                data={
                    "id": _entity_id(ctx, "ARCHETYPE", deck["archetype"]),
                    "finish": deck["finish"],
                    "summary": deck["summary"],
                    "heading": ctx.segment.name,
                },
            )
        ]
        for card in cards:
            entity = ctx.entity("CARD", card)
            visuals.append(
                DraftVisual(
                    kind="image",
                    role="card",
                    entity=entity,
                    caption=card,
                )
            )
        candidate_id = _entity_id(ctx, "ARCHETYPE", deck["archetype"])
        candidates.append(VisualCandidate(id=candidate_id, visuals=visuals))
    return candidates


def breakout_cards(ctx: BindingContext) -> list[VisualCandidate]:
    candidates = []
    for card in ctx.fields["breakout_cards"]:
        entity = ctx.entity("CARD", card["card"])
        data = {
            "id": entity.id,
            "heading": ctx.segment.name,
            "archetype": card["archetype"],
            "play_rate_pct": card["play_rate_pct"],
            "delta_pct": card["delta_pct"],
            "summary": card["summary"],
        }
        if card.get("keywords"):
            data["keywords"] = card["keywords"]
        visual = DraftVisual(
            kind="image",
            entity=entity,
            caption=card["card"],
            data=data,
        )
        candidates.append(VisualCandidate(id=entity.id, visuals=[visual]))
    return candidates
