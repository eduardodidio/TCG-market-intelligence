"""Tests for matchup analyzer — matrix, trends, meta report."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from src.decks.matchup_analyzer import (
    build_matchup_matrix,
    calculate_win_rate_trends,
    get_meta_report,
)

# ---------------------------------------------------------------------------
# Mock game result
# ---------------------------------------------------------------------------


@dataclass
class MockResult:
    game_type: str = "ai_vs_ai"
    deck_a_name: str = "Deck A"
    deck_b_name: str = "Deck B"
    winner_idx: int | None = 0
    played_at: datetime | None = None


# ---------------------------------------------------------------------------
# build_matchup_matrix
# ---------------------------------------------------------------------------


class TestBuildMatchupMatrix:
    def test_two_results_even_record(self):
        results = [
            MockResult(deck_a_name="Deck A", deck_b_name="Deck B", winner_idx=0),
            MockResult(deck_a_name="Deck A", deck_b_name="Deck B", winner_idx=1),
        ]
        matrix = build_matchup_matrix(results, min_games=2)
        assert len(matrix.cells) == 1
        cell = matrix.cells[0]
        assert cell.games == 2
        # Pair is normalized alphabetically: ("deck a", "deck b")
        # First result: winner=0 -> deck a wins -> wins_a + 1
        # Second result: winner=1 -> deck b wins -> wins_b + 1
        assert cell.wins_a == 1
        assert cell.wins_b == 1

    def test_min_games_filter(self):
        results = [
            MockResult(deck_a_name="Deck A", deck_b_name="Deck B", winner_idx=0),
        ]
        matrix = build_matchup_matrix(results, min_games=2)
        # Only 1 game, below threshold
        assert len(matrix.cells) == 0

    def test_empty_results(self):
        matrix = build_matchup_matrix([], min_games=1)
        assert matrix.cells == []
        assert matrix.meta_scores == []
        assert matrix.deck_names == []

    def test_normalized_pair_order(self):
        """B vs A should produce the same cell as A vs B."""
        results = [
            MockResult(deck_a_name="Zebra", deck_b_name="Alpha", winner_idx=0),
            MockResult(deck_a_name="Alpha", deck_b_name="Zebra", winner_idx=0),
        ]
        matrix = build_matchup_matrix(results, min_games=2)
        assert len(matrix.cells) == 1
        cell = matrix.cells[0]
        # Pair is ("alpha", "zebra") alphabetically
        # Result 1: deck_a="Zebra" wins (winner_idx=0). Winning name=zebra, pair[1]=zebra => wins_b
        # Result 2: deck_a="Alpha" wins (winner_idx=0). Winning name=alpha, pair[0]=alpha => wins_a
        assert cell.games == 2

    def test_meta_score_calculation(self):
        """meta_score = win_rate * log2(unique_opponents_beaten + 1)"""
        results = [
            MockResult(deck_a_name="A", deck_b_name="B", winner_idx=0),
            MockResult(deck_a_name="A", deck_b_name="B", winner_idx=0),
        ]
        matrix = build_matchup_matrix(results, min_games=1)
        # Deck A: 2 wins, 0 losses, 1 unique opponent beaten
        a_score = next(s for s in matrix.meta_scores if s.deck_name == "a")
        expected = 1.0 * math.log2(1 + 1)  # = 1.0
        assert a_score.meta_score == round(expected, 4)

    def test_ignores_goldfish_game_type(self):
        results = [
            MockResult(game_type="goldfish", deck_a_name="A", deck_b_name="B", winner_idx=0),
        ]
        matrix = build_matchup_matrix(results, min_games=1)
        assert matrix.cells == []


# ---------------------------------------------------------------------------
# calculate_win_rate_trends
# ---------------------------------------------------------------------------


class TestCalculateWinRateTrends:
    def test_single_period(self):
        now = datetime(2026, 1, 1)
        results = [
            MockResult(deck_a_name="X", deck_b_name="Y", winner_idx=0, played_at=now),
            MockResult(
                deck_a_name="X",
                deck_b_name="Y",
                winner_idx=1,
                played_at=now + timedelta(hours=1),
            ),
        ]
        trend = calculate_win_rate_trends(results, "X", period_days=7)
        assert trend.deck_name == "X"
        assert len(trend.periods) == 1
        assert trend.game_counts[0] == 2
        assert trend.win_rates[0] == 0.5

    def test_no_games_for_deck(self):
        results = [
            MockResult(
                deck_a_name="A",
                deck_b_name="B",
                winner_idx=0,
                played_at=datetime(2026, 1, 1),
            ),
        ]
        trend = calculate_win_rate_trends(results, "Unknown Deck", period_days=7)
        assert trend.deck_name == "Unknown Deck"
        assert trend.periods == []
        assert trend.win_rates == []


# ---------------------------------------------------------------------------
# get_meta_report
# ---------------------------------------------------------------------------


class TestGetMetaReport:
    def test_sorted_by_meta_score_desc(self):
        results = [
            MockResult(deck_a_name="A", deck_b_name="B", winner_idx=0),
            MockResult(deck_a_name="A", deck_b_name="B", winner_idx=0),
            MockResult(deck_a_name="A", deck_b_name="B", winner_idx=0),
            MockResult(deck_a_name="A", deck_b_name="C", winner_idx=0),
            MockResult(deck_a_name="A", deck_b_name="C", winner_idx=0),
            MockResult(deck_a_name="A", deck_b_name="C", winner_idx=0),
            MockResult(deck_a_name="B", deck_b_name="C", winner_idx=0),
            MockResult(deck_a_name="B", deck_b_name="C", winner_idx=0),
            MockResult(deck_a_name="B", deck_b_name="C", winner_idx=0),
        ]
        report = get_meta_report(results, min_games=3)
        assert len(report) >= 1
        # A wins all 6 against 2 unique opponents => highest meta_score
        assert report[0].deck_name == "a"
        # Scores are descending
        for i in range(len(report) - 1):
            assert report[i].meta_score >= report[i + 1].meta_score

    def test_min_games_filter(self):
        results = [
            MockResult(deck_a_name="A", deck_b_name="B", winner_idx=0),
            MockResult(deck_a_name="A", deck_b_name="B", winner_idx=0),
        ]
        report = get_meta_report(results, min_games=5)
        # A has only 2 games, below min_games=5
        assert len(report) == 0
