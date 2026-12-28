"""Tests for multiplayer (3-4 player) FFA engine."""

from __future__ import annotations

import random

import pytest

from src.decks.multiplayer_engine import (
    MultiplayerResult,
    MultiplayerState,
    advance_turn_mp,
    check_win_condition_mp,
    choose_defender,
    initialize_multiplayer,
    run_ai_multiplayer,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _simple_deck(n: int = 20) -> list[dict]:
    """Create a minimal deck of n basic creature cards."""
    return [
        {
            "name_en": f"Bear {i}",
            "type_line": "Creature — Bear",
            "power": "2",
            "toughness": "2",
            "mana_cost": "{1}{G}",
            "quantity": 1,
        }
        for i in range(n)
    ]


def _deck_with_lands(creatures: int = 10, lands: int = 10) -> list[dict]:
    """Deck mixing creatures and lands for a playable game."""
    cards: list[dict] = []
    for i in range(lands):
        cards.append(
            {
                "name_en": f"Forest {i}",
                "type_line": "Basic Land — Forest",
                "quantity": 1,
            }
        )
    for i in range(creatures):
        cards.append(
            {
                "name_en": f"Bear {i}",
                "type_line": "Creature — Bear",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{1}{G}",
                "quantity": 1,
            }
        )
    return cards


# ---------------------------------------------------------------------------
# initialize_multiplayer
# ---------------------------------------------------------------------------


class TestInitializeMultiplayer:
    def test_three_players(self):
        decks = [_simple_deck() for _ in range(3)]
        state = initialize_multiplayer(decks, rng=random.Random(42))
        assert isinstance(state, MultiplayerState)
        assert state.num_players == 3
        assert len(state.game.players) == 3

    def test_four_players(self):
        decks = [_simple_deck() for _ in range(4)]
        state = initialize_multiplayer(decks, rng=random.Random(42))
        assert state.num_players == 4
        assert len(state.game.players) == 4

    def test_two_players_raises(self):
        decks = [_simple_deck() for _ in range(2)]
        with pytest.raises(ValueError, match="3-4 players"):
            initialize_multiplayer(decks)

    def test_five_players_raises(self):
        decks = [_simple_deck() for _ in range(5)]
        with pytest.raises(ValueError, match="3-4 players"):
            initialize_multiplayer(decks)

    def test_each_player_draws_seven(self):
        decks = [_simple_deck(20) for _ in range(3)]
        state = initialize_multiplayer(decks, rng=random.Random(42))
        for idx in range(3):
            p = state.game.players[idx]
            assert len(p.hand) == 7
            assert len(p.library) == 20 - 7


# ---------------------------------------------------------------------------
# advance_turn_mp
# ---------------------------------------------------------------------------


class TestAdvanceTurnMp:
    def test_rotates_to_next_player(self):
        decks = [_simple_deck() for _ in range(3)]
        state = initialize_multiplayer(decks, rng=random.Random(42))
        assert state.game.active_player == 0
        advance_turn_mp(state)
        assert state.game.active_player == 1

    def test_skips_eliminated_player(self):
        decks = [_simple_deck() for _ in range(3)]
        state = initialize_multiplayer(decks, rng=random.Random(42))
        # Eliminate player 1
        state.eliminated.add(1)
        state.game.active_player = 0
        advance_turn_mp(state)
        # Should skip player 1 and go to player 2
        assert state.game.active_player == 2


# ---------------------------------------------------------------------------
# choose_defender
# ---------------------------------------------------------------------------


class TestChooseDefender:
    def test_targets_lowest_life(self):
        decks = [_simple_deck() for _ in range(3)]
        state = initialize_multiplayer(decks, rng=random.Random(42))
        # Set different life totals — no creatures on board, so
        # board threat is 0 for all; falls through to lowest life
        state.game.players[1].life = 10
        state.game.players[2].life = 30
        defender = choose_defender(state, 0)
        assert defender == 1


# ---------------------------------------------------------------------------
# check_win_condition_mp
# ---------------------------------------------------------------------------


class TestCheckWinConditionMp:
    def test_single_alive_wins(self):
        decks = [_simple_deck() for _ in range(3)]
        state = initialize_multiplayer(decks, rng=random.Random(42))
        state.eliminated.add(0)
        state.eliminated.add(1)
        check_win_condition_mp(state)
        assert state.game_over is True
        assert state.winner == 2

    def test_multiple_alive_no_winner(self):
        decks = [_simple_deck() for _ in range(3)]
        state = initialize_multiplayer(decks, rng=random.Random(42))
        state.eliminated.add(0)
        check_win_condition_mp(state)
        assert state.game_over is False
        assert state.winner is None


# ---------------------------------------------------------------------------
# run_ai_multiplayer
# ---------------------------------------------------------------------------


class TestRunAiMultiplayer:
    def test_completes_within_max_turns(self):
        decks = [_deck_with_lands() for _ in range(3)]
        result = run_ai_multiplayer(
            decks,
            max_turns=20,
            difficulty="basic",
            rng=random.Random(42),
        )
        assert isinstance(result, MultiplayerResult)
        assert result.total_turns <= 20

    def test_result_has_correct_num_players(self):
        decks = [_deck_with_lands() for _ in range(4)]
        result = run_ai_multiplayer(
            decks,
            max_turns=15,
            difficulty="basic",
            rng=random.Random(42),
        )
        assert result.num_players == 4

    def test_result_has_winner(self):
        decks = [_deck_with_lands() for _ in range(3)]
        result = run_ai_multiplayer(
            decks,
            max_turns=30,
            difficulty="basic",
            rng=random.Random(42),
        )
        assert result.winner >= 0
        assert result.winner < 3

    def test_result_has_final_life(self):
        decks = [_deck_with_lands() for _ in range(3)]
        result = run_ai_multiplayer(
            decks,
            max_turns=20,
            difficulty="basic",
            rng=random.Random(42),
        )
        assert len(result.final_life) == 3
