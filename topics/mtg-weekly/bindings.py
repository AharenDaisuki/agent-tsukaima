"""Turn MTGWeekly analysis fields into visuals for its templates."""

from tsukaima.bindings import BindingContext, DraftVisual, VisualCandidate

MAX_ROWS = 6


def meta_share(ctx: BindingContext) -> list[VisualCandidate]:
    rows = sorted(ctx.fields["meta_share"], key=lambda r: r["share_pct"], reverse=True)
    visual = DraftVisual(
        kind="chart",
        caption=ctx.segment.name,
        data={"subtitle": "Share of the Standard field", "rows": rows[:MAX_ROWS]},
    )
    return [VisualCandidate(id="share", visuals=[visual])]


def breakout_cards(ctx: BindingContext) -> list[VisualCandidate]:
    candidates = []
    for card in ctx.fields["breakout_cards"]:
        entity = ctx.entity("CARD", card["card"])
        visual = DraftVisual(
            kind="image",
            entity=entity,
            caption=card["card"],
            data={
                "heading": ctx.segment.name,
                "archetype": card["archetype"],
                "play_rate_pct": card["play_rate_pct"],
                "delta_pct": card["delta_pct"],
                "summary": card["summary"],
            },
        )
        candidates.append(VisualCandidate(id=entity.id, visuals=[visual]))
    return candidates
