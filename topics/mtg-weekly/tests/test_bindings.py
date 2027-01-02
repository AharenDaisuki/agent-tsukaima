from pathlib import Path

from tsukaima.analysis import Analysis
from tsukaima.bindings import build_candidates
from tsukaima.templates import discover_templates
from tsukaima.topic import load_topic

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures" / "mtg-weekly" / "episodes" / "sample"
MAX_BAR_ROWS = 6
KEEP_BEFORE_OTHER = 5
ITERATION_SUMMARY_CHARS = 400
ITERATION_NOTE_CHARS = 240
MATRIX_MAX_DECKS = 8
CELL_ID_SEPARATOR = "--vs--"


def _topic():
    builtin = discover_templates(ROOT / "packages" / "render" / "templates")
    return load_topic(ROOT / "topics", "mtg-weekly", builtin)


def _candidate(analysis, segment, template):
    topic = _topic()
    return next(
        item
        for item in build_candidates(topic, analysis)
        if item.segment == segment and item.template == template
    )


def test_share_bars_merge_other_and_keep_short_lists():
    topic_analysis = Analysis.from_file(FIXTURES / "analysis.json")
    one = topic_analysis.model_copy(deep=True)
    one.fields["meta_share"] = one.fields["meta_share"][:1]
    assert len(_candidate(one, "meta_share", "meta_share_bars").visuals[0].data["rows"]) == 1

    six = topic_analysis.model_copy(deep=True)
    six_rows = _candidate(six, "meta_share", "meta_share_bars").visuals[0].data["rows"]
    assert len(six_rows) == MAX_BAR_ROWS

    ten = topic_analysis.model_copy(deep=True)
    extra = [
        {"archetype": f"Deck {index}", "share_pct": 1.0, "delta_pct": 0.0} for index in range(4)
    ]
    ten.fields["meta_share"] = [*ten.fields["meta_share"], *extra]
    rows = _candidate(ten, "meta_share", "meta_share_bars").visuals[0].data["rows"]
    assert len(rows) == MAX_BAR_ROWS
    assert rows[-1]["archetype"] == "Other"
    assert rows[KEEP_BEFORE_OTHER - 1]["archetype"] != "Other"


def test_scatter_keeps_decks_with_share_and_winrate():
    analysis = Analysis.from_file(FIXTURES / "analysis.json")
    points = _candidate(analysis, "meta_share", "meta_share_scatter").visuals[0].data["points"]
    names = {point["archetype"] for point in points}
    assert "Izzet Prowess" in names
    assert "Unknown" not in names
    assert all("share_pct" in point and "win_rate_pct" in point for point in points)


def test_spotlight_uses_repeatable_card_slots():
    analysis = Analysis.from_file(FIXTURES / "analysis.json")
    candidate = _candidate(analysis, "pickup_decklist", "deck_spotlight")
    cards = [visual for visual in candidate.visuals if visual.role == "card"]
    assert 1 <= len(cards) <= 4
    topic = _topic()
    template = topic.scene_templates.get("deck_spotlight")
    template.match_visuals(candidate.visuals, "spotlight")
    too_many = candidate.visuals + [candidate.visuals[-1]] * 4
    try:
        template.match_visuals(too_many, "spotlight")
    except Exception as exc:
        assert "at most" in str(exc)
    else:
        raise AssertionError("expected max_count rejection")


def test_matchup_matrix_assigns_cell_ids_and_caps_decks():
    analysis = Analysis.from_file(FIXTURES / "analysis.json")
    candidate = _candidate(analysis, "win_rate", "matchup_matrix")
    decks = candidate.visuals[0].data["decks"]
    assert 1 <= len(decks) <= MATRIX_MAX_DECKS
    first = decks[0]
    assert first["id"]
    assert first["cells"][0]["id"] == f"{first['id']}{CELL_ID_SEPARATOR}{first['id']}"
    opponent = next(cell for cell in first["cells"] if not cell["mirror"])
    opponent_id = next(deck["id"] for deck in decks if deck["archetype"] == opponent["opponent"])
    assert opponent["id"] == f"{first['id']}{CELL_ID_SEPARATOR}{opponent_id}"
    topic = _topic()
    topic.scene_templates.get("matchup_matrix").match_visuals(candidate.visuals, "matrix")

    crowded = analysis.model_copy(deep=True)
    extra = []
    for index in range(MATRIX_MAX_DECKS):
        extra.append(
            {
                "archetype": f"Deck {index}",
                "win_rate_pct": 50.0,
                "matches": 10,
                "matchups": [],
            }
        )
    crowded.fields["winrate_matrix"] = [*crowded.fields["winrate_matrix"], *extra]
    capped = _candidate(crowded, "win_rate", "matchup_matrix").visuals[0].data["decks"]
    assert len(capped) == MATRIX_MAX_DECKS


def test_iteration_signals_accept_schema_length_limits():
    analysis = Analysis.from_file(FIXTURES / "analysis.json")
    analysis.fields["deck_iteration"][0]["summary"] = "S" * ITERATION_SUMMARY_CHARS
    analysis.fields["deck_iteration"][0]["insufficient"] = True
    analysis.fields["deck_iteration"][0]["card_impact"] = {
        "error": "E" * ITERATION_NOTE_CHARS,
        "n_observations": 0,
        "coefficients": [],
    }
    topic = _topic()
    analysis.validate_for(topic)
    candidate = _candidate(analysis, "deck_iteration", "iteration_signals")
    data = candidate.visuals[0].data
    assert data["summary"] == "S" * ITERATION_SUMMARY_CHARS
    assert data["note"] == "E" * ITERATION_NOTE_CHARS
    topic.scene_templates.get("iteration_signals").match_visuals(candidate.visuals, "iteration")
