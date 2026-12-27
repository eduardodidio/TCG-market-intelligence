"""Tests for the round-robin tournament engine (T07)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from src.decks.tournament import (
    MatchupResult,
    TournamentResult,
    TournamentStanding,
    run_tournament,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_deck(name: str) -> dict:
    """Create a minimal deck dict for testing."""
    return {
        "cards": [
            {"name_en": "Forest", "quantity": 20, "type_line": "Basic Land - Forest"},
            {
                "name_en": "Llanowar Elves",
                "quantity": 4,
                "type_line": "Creature - Elf Druid",
                "mana_cost": "{G}",
                "power": "1",
                "toughness": "1",
            },
        ],
        "commander_name": None,
        "deck_name": name,
    }


def _mock_duel_a_wins(*args, **kwargs) -> dict:
    """Player 0 (first deck passed) always wins."""
    return {"winner": 0, "turns_played": 10}


def _mock_duel_b_wins(*args, **kwargs) -> dict:
    """Player 1 (second deck passed) always wins."""
    return {"winner": 1, "turns_played": 8}


def _mock_duel_draw(*args, **kwargs) -> dict:
    """No winner — draw."""
    return {"winner": None, "turns_played": 30}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestTournamentDataclasses:
    def test_matchup_result_fields(self):
        m = MatchupResult(
            deck_a_idx=0,
            deck_b_idx=1,
            wins_a=3,
            wins_b=2,
            games_played=5,
            avg_turns=10.5,
        )
        assert m.wins_a == 3
        assert m.games_played == 5

    def test_tournament_standing_fields(self):
        s = TournamentStanding(
            deck_idx=0,
            deck_name="Alpha",
            wins=4,
            losses=1,
            win_rate=0.8,
            avg_kill_turn=9.0,
        )
        assert s.win_rate == 0.8

    def test_tournament_result_fields(self):
        r = TournamentResult(
            deck_names=["A", "B"],
            matchups=[],
            standings=[],
            total_games=0,
        )
        assert r.deck_names == ["A", "B"]


class TestRunTournament2Decks:
    """2-deck tournament = 1 matchup."""

    @patch("src.decks.tournament._run_single_duel", side_effect=_mock_duel_a_wins)
    def test_2_decks_1_matchup(self, mock_duel):
        decks = [_make_deck("Alpha"), _make_deck("Beta")]
        result = run_tournament(decks, games_per_matchup=3)

        assert len(result.matchups) == 1
        assert result.total_games == 3
        assert result.deck_names == ["Alpha", "Beta"]

    @patch("src.decks.tournament._run_single_duel", side_effect=_mock_duel_a_wins)
    def test_2_decks_a_wins_all_when_first(self, mock_duel):
        """When player 0 always wins, deck A wins games 0,2 (A first)
        and deck B wins game 1 (B first, B is player 0)."""
        decks = [_make_deck("Alpha"), _make_deck("Beta")]
        result = run_tournament(decks, games_per_matchup=3)

        matchup = result.matchups[0]
        # Games: 0 (A first, A wins), 1 (B first, B wins), 2 (A first, A wins)
        assert matchup.wins_a == 2
        assert matchup.wins_b == 1
        assert matchup.games_played == 3


class TestRunTournament3Decks:
    """3-deck tournament = 3 matchups."""

    @patch("src.decks.tournament._run_single_duel", side_effect=_mock_duel_a_wins)
    def test_3_decks_3_matchups(self, mock_duel):
        decks = [_make_deck("A"), _make_deck("B"), _make_deck("C")]
        result = run_tournament(decks, games_per_matchup=2)

        assert len(result.matchups) == 3
        assert result.total_games == 6  # 3 matchups x 2 games


class TestRunTournament4Decks:
    """4-deck tournament = 6 matchups."""

    @patch("src.decks.tournament._run_single_duel", side_effect=_mock_duel_a_wins)
    def test_4_decks_6_matchups(self, mock_duel):
        decks = [_make_deck(n) for n in ["A", "B", "C", "D"]]
        result = run_tournament(decks, games_per_matchup=1)

        assert len(result.matchups) == 6
        assert result.total_games == 6


class TestStandingsSorted:
    """Standings must be sorted by win_rate descending."""

    @patch("src.decks.tournament._run_single_duel", side_effect=_mock_duel_a_wins)
    def test_standings_sorted_by_win_rate(self, mock_duel):
        """Player 0 always wins, so the deck that appears as 'first' more
        often in pairings should have a higher win rate."""
        decks = [_make_deck("A"), _make_deck("B"), _make_deck("C")]
        result = run_tournament(decks, games_per_matchup=5)

        win_rates = [s.win_rate for s in result.standings]
        assert win_rates == sorted(win_rates, reverse=True)

    @patch("src.decks.tournament._run_single_duel", side_effect=_mock_duel_draw)
    def test_all_draws_equal_standings(self, mock_duel):
        decks = [_make_deck("A"), _make_deck("B")]
        result = run_tournament(decks, games_per_matchup=3)

        for s in result.standings:
            assert s.wins == 0
            assert s.losses == 0
            assert s.win_rate == 0.0


class TestAlternatingFirstPlayer:
    """Verify that who goes first alternates between games."""

    @patch("src.decks.tournament._run_single_duel")
    def test_alternation_calls(self, mock_duel):
        """Check that deck order is swapped on even-numbered games."""
        mock_duel.return_value = {"winner": 0, "turns_played": 10}

        decks = [_make_deck("A"), _make_deck("B")]
        run_tournament(decks, games_per_matchup=4)

        assert mock_duel.call_count == 4

        # _run_single_duel(first_deck, second_deck, max_turns, difficulty)
        # Game 0: A first, Game 1: B first (swapped),
        # Game 2: A first, Game 3: B first (swapped)
        calls = mock_duel.call_args_list
        assert calls[0][0][0]["deck_name"] == "A"  # game 0: A first
        assert calls[1][0][0]["deck_name"] == "B"  # game 1: B first (swapped)
        assert calls[2][0][0]["deck_name"] == "A"  # game 2: A first
        assert calls[3][0][0]["deck_name"] == "B"  # game 3: B first (swapped)


class TestValidation:
    def test_too_few_decks(self):
        with pytest.raises(ValueError, match="at least 2"):
            run_tournament([_make_deck("A")])

    def test_too_many_decks(self):
        decks = [_make_deck(f"D{i}") for i in range(5)]
        with pytest.raises(ValueError, match="at most 4"):
            run_tournament(decks)


class TestDefaultDeckNames:
    @patch("src.decks.tournament._run_single_duel", side_effect=_mock_duel_draw)
    def test_missing_deck_name_gets_default(self, mock_duel):
        decks = [
            {"cards": [], "commander_name": None},
            {"cards": [], "commander_name": None, "deck_name": "Beta"},
        ]
        result = run_tournament(decks, games_per_matchup=1)
        assert result.deck_names[0] == "Deck 0"
        assert result.deck_names[1] == "Beta"


class TestSingleGameMatchup:
    """Test tournament with games_per_matchup=1."""

    @patch("src.decks.tournament._run_single_duel", side_effect=_mock_duel_a_wins)
    def test_single_game_produces_1_matchup(self, mock_duel):
        decks = [_make_deck("A"), _make_deck("B")]
        result = run_tournament(decks, games_per_matchup=1)

        assert result.total_games == 1
        assert len(result.matchups) == 1
        matchup = result.matchups[0]
        assert matchup.games_played == 1
        # With 1 game, A goes first (game 0 is even) so A wins
        assert matchup.wins_a == 1
        assert matchup.wins_b == 0

    @patch("src.decks.tournament._run_single_duel", side_effect=_mock_duel_b_wins)
    def test_single_game_b_wins(self, mock_duel):
        """Player 1 always wins → with 1 game, B wins (A goes first, B is player 1)."""
        decks = [_make_deck("A"), _make_deck("B")]
        result = run_tournament(decks, games_per_matchup=1)

        matchup = result.matchups[0]
        assert matchup.wins_a == 0
        assert matchup.wins_b == 1


class TestTournamentIntegrationUnmocked:
    """Run tournament with actual run_ai_duel (no mocks)."""

    def test_2_deck_real_duel(self):
        """Tournament with actual AI duels completes without error."""
        cards = [
            {"name_en": f"Forest_{i}", "quantity": 1, "type_line": "Basic Land - Forest"}
            for i in range(15)
        ] + [
            {
                "name_en": f"Bear_{i}",
                "quantity": 1,
                "type_line": "Creature - Bear",
                "mana_cost": "{1}{G}",
                "power": "2",
                "toughness": "2",
            }
            for i in range(10)
        ]
        decks = [
            {"cards": cards, "commander_name": None, "deck_name": "Bears A"},
            {"cards": cards, "commander_name": None, "deck_name": "Bears B"},
        ]
        result = run_tournament(decks, games_per_matchup=1, max_turns=5)

        assert isinstance(result, TournamentResult)
        assert result.total_games == 1
        assert len(result.standings) == 2
        # Both decks should appear in standings
        names = {s.deck_name for s in result.standings}
        assert "Bears A" in names
        assert "Bears B" in names
