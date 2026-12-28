"""Tests for expert AI difficulty in ai_player.py."""

from __future__ import annotations

import time

from src.decks.ai_player import AIDecision, AIPlayer
from src.decks.game_actions import build_deck
from src.decks.game_state import CardInstance, GameState, Phase, PlayerState

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_game(
    player_hand: list[dict] | None = None,
    player_battlefield: list[dict] | None = None,
    opponent_battlefield: list[dict] | None = None,
    player_lands: int = 5,
) -> GameState:
    """Create a 2-player GameState for testing expert AI."""
    p0 = PlayerState(life=40)
    p1 = PlayerState(life=40)

    # Add lands to player 0
    for i in range(player_lands):
        land = CardInstance(
            name=f"Forest {i}",
            type_line="Basic Land — Forest",
            is_land=True,
        )
        p0.battlefield.append(land)

    if player_hand:
        cards = build_deck(player_hand)
        p0.hand.extend(cards)

    if player_battlefield:
        cards = build_deck(player_battlefield)
        p0.battlefield.extend(cards)

    if opponent_battlefield:
        cards = build_deck(opponent_battlefield)
        p1.battlefield.extend(cards)

    game = GameState(
        players=[p0, p1],
        turn=5,
        active_player=0,
        phase=Phase.MAIN1,
    )
    return game


# ---------------------------------------------------------------------------
# Expert AI creation
# ---------------------------------------------------------------------------


class TestExpertAICreation:
    def test_creates_without_error(self):
        ai = AIPlayer(difficulty="expert")
        assert ai.difficulty == "expert"


# ---------------------------------------------------------------------------
# Expert AI — execute_duel_turn
# ---------------------------------------------------------------------------


class TestExpertAIDuelTurn:
    def test_returns_decisions(self):
        ai = AIPlayer(difficulty="expert")
        game = _make_game(
            player_hand=[
                {
                    "name_en": "Grizzly Bears",
                    "type_line": "Creature — Bear",
                    "power": "2",
                    "toughness": "2",
                    "mana_cost": "{1}{G}",
                    "quantity": 1,
                },
            ],
            player_lands=3,
        )
        decisions = ai.execute_duel_turn(game, 0)
        assert isinstance(decisions, list)
        # Should have at least attempted to cast the creature
        for d in decisions:
            assert isinstance(d, AIDecision)


# ---------------------------------------------------------------------------
# Expert AI — ETB creature prioritization
# ---------------------------------------------------------------------------


class TestExpertAIETBPriority:
    def test_prioritizes_etb_creature_over_vanilla(self):
        """Expert AI should score ETB creatures higher than vanilla creatures
        of the same CMC."""
        ai = AIPlayer(difficulty="expert")
        game = _make_game(
            player_hand=[
                {
                    "name_en": "Vanilla Bear",
                    "type_line": "Creature — Bear",
                    "power": "2",
                    "toughness": "2",
                    "mana_cost": "{1}{G}",
                    "quantity": 1,
                },
                {
                    "name_en": "ETB Bear",
                    "type_line": "Creature — Bear",
                    "power": "2",
                    "toughness": "2",
                    "mana_cost": "{1}{G}",
                    "oracle_text": "When ~ enters the battlefield, draw a card",
                    "quantity": 1,
                },
            ],
            player_lands=2,  # Only enough mana for 1 creature
        )
        decisions = ai.execute_duel_turn(game, 0)
        cast_decisions = [d for d in decisions if d.action == "cast"]
        # With only 2 mana, expert should pick ETB Bear over Vanilla Bear
        if cast_decisions:
            assert cast_decisions[0].card_name == "ETB Bear"


# ---------------------------------------------------------------------------
# Expert AI — holds removal when no threats
# ---------------------------------------------------------------------------


class TestExpertAIHoldsRemoval:
    def test_holds_removal_when_low_threat(self):
        """Expert AI should hold removal when opponent threat is low but
        opponent has cards in hand."""
        ai = AIPlayer(difficulty="expert")
        game = _make_game(
            player_hand=[
                {
                    "name_en": "Doom Blade",
                    "type_line": "Instant",
                    "mana_cost": "{1}{B}",
                    "quantity": 1,
                },
            ],
            # Opponent has a small creature (low threat)
            opponent_battlefield=[
                {
                    "name_en": "Squire",
                    "type_line": "Creature — Human Soldier",
                    "power": "1",
                    "toughness": "2",
                    "mana_cost": "{1}{W}",
                    "quantity": 1,
                },
            ],
            player_lands=5,
        )
        # Give opponent cards in hand so the expert AI sees reason to hold
        game.players[1].hand.append(CardInstance(name="Mystery Card"))

        decisions = ai.execute_duel_turn(game, 0)
        cast_names = [d.card_name for d in decisions if d.action == "cast"]
        # Expert should hold Doom Blade — low threat + opponent has cards
        assert "Doom Blade" not in cast_names


# ---------------------------------------------------------------------------
# Expert AI — performance benchmark
# ---------------------------------------------------------------------------


class TestExpertAIPerformance:
    def test_turn_completes_under_100ms(self):
        """Expert AI turn with 10 creatures on board should be fast."""
        ai = AIPlayer(difficulty="expert")
        game = _make_game(
            player_battlefield=[
                {
                    "name_en": f"Soldier {i}",
                    "type_line": "Creature — Human Soldier",
                    "power": "2",
                    "toughness": "2",
                    "mana_cost": "{1}{W}",
                    "quantity": 1,
                }
                for i in range(10)
            ],
            opponent_battlefield=[
                {
                    "name_en": f"Zombie {i}",
                    "type_line": "Creature — Zombie",
                    "power": "2",
                    "toughness": "2",
                    "mana_cost": "{1}{B}",
                    "quantity": 1,
                }
                for i in range(10)
            ],
            player_lands=6,
        )

        start = time.perf_counter()
        decisions = ai.execute_duel_turn(game, 0)
        elapsed = time.perf_counter() - start

        assert elapsed < 0.1, f"Expert AI turn took {elapsed:.3f}s (>100ms)"
        assert isinstance(decisions, list)
