"""Unit tests for the 2-player duel engine."""

from __future__ import annotations

import random

import pytest

from src.decks.duel_engine import (
    DuelState,
    advance_turn,
    check_win_condition,
    declare_attackers,
    declare_blockers,
    initialize_duel,
    resolve_combat,
)
from src.decks.game_state import CardInstance, Phase

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_deck(n: int = 30, prefix: str = "Card") -> list[dict]:
    """Generate a simple deck of N creatures + lands."""
    cards: list[dict] = []
    for i in range(n):
        if i < n // 3:
            cards.append(
                {
                    "name": f"{prefix} Land {i}",
                    "type_line": "Basic Land — Forest",
                    "quantity": 1,
                }
            )
        else:
            cards.append(
                {
                    "name": f"{prefix} Creature {i}",
                    "type_line": "Creature — Beast",
                    "mana_cost": "{2}{G}",
                    "power": "3",
                    "toughness": "3",
                    "quantity": 1,
                }
            )
    return cards


def _make_commander(name: str = "TestCommander", power: int = 5, toughness: int = 5) -> dict:
    return {
        "name": name,
        "type_line": "Legendary Creature — Dragon",
        "mana_cost": "{3}{R}{R}",
        "power": str(power),
        "toughness": str(toughness),
        "quantity": 1,
    }


def _place_creature_on_battlefield(
    state: DuelState,
    player_idx: int,
    name: str = "TestCreature",
    power: int = 3,
    toughness: int = 3,
    is_commander: bool = False,
) -> CardInstance:
    """Helper: put a creature directly on a player's battlefield."""
    card = CardInstance(
        name=name,
        type_line="Creature — Beast",
        power=str(power),
        toughness=str(toughness),
        is_commander=is_commander,
    )
    state.game.players[player_idx].battlefield.append(card)
    return card


# ---------------------------------------------------------------------------
# Tests: initialize_duel
# ---------------------------------------------------------------------------


class TestInitializeDuel:
    def test_both_players_draw_7(self):
        deck_a = _make_deck(30, "A")
        deck_b = _make_deck(30, "B")
        duel = initialize_duel(deck_a, deck_b, rng=random.Random(42))

        assert len(duel.game.players) == 2
        assert len(duel.game.players[0].hand) == 7
        assert len(duel.game.players[1].hand) == 7

    def test_library_size_after_draw(self):
        deck_a = _make_deck(30, "A")
        deck_b = _make_deck(30, "B")
        duel = initialize_duel(deck_a, deck_b, rng=random.Random(42))

        assert len(duel.game.players[0].library) == 30 - 7
        assert len(duel.game.players[1].library) == 30 - 7

    def test_commanders_in_command_zone(self):
        deck_a = _make_deck(30, "A")
        deck_a.append(_make_commander("CmdA"))
        deck_b = _make_deck(30, "B")
        deck_b.append(_make_commander("CmdB"))

        duel = initialize_duel(
            deck_a, deck_b, commander_a="CmdA", commander_b="CmdB", rng=random.Random(42)
        )

        assert len(duel.game.players[0].command_zone) == 1
        assert duel.game.players[0].command_zone[0].name == "CmdA"
        assert len(duel.game.players[1].command_zone) == 1
        assert duel.game.players[1].command_zone[0].name == "CmdB"

    def test_active_player_starts_at_0(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        assert duel.game.active_player == 0
        assert duel.game.turn == 1
        assert duel.game.phase == Phase.MAIN1

    def test_duel_state_defaults(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        assert duel.combat is None
        assert duel.winner is None
        assert duel.game_over is False


# ---------------------------------------------------------------------------
# Tests: advance_turn
# ---------------------------------------------------------------------------


class TestAdvanceTurn:
    def test_toggles_active_player(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        assert duel.game.active_player == 0

        advance_turn(duel)
        assert duel.game.active_player == 1
        assert duel.game.turn == 2

        advance_turn(duel)
        assert duel.game.active_player == 0
        assert duel.game.turn == 3

    def test_untaps_active_player_only(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))

        # Put tapped creatures on both players
        c0 = _place_creature_on_battlefield(duel, 0, "P0 Creature")
        c0.tapped = True
        c1 = _place_creature_on_battlefield(duel, 1, "P1 Creature")
        c1.tapped = True

        # Advance to player 1's turn
        advance_turn(duel)
        assert duel.game.active_player == 1

        # Player 1's creature should be untapped, player 0's stays tapped
        assert not c1.tapped
        assert c0.tapped

    def test_draws_a_card(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        hand_before = len(duel.game.players[1].hand)
        lib_before = len(duel.game.players[1].library)

        advance_turn(duel)  # player 1's turn

        assert len(duel.game.players[1].hand) == hand_before + 1
        assert len(duel.game.players[1].library) == lib_before - 1


# ---------------------------------------------------------------------------
# Tests: declare_attackers
# ---------------------------------------------------------------------------


class TestDeclareAttackers:
    def test_valid_attackers_tapped(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        c = _place_creature_on_battlefield(duel, 0, "Attacker", 4, 4)
        assert not c.tapped

        declare_attackers(duel, [c.instance_id])

        assert c.tapped
        assert duel.combat is not None
        assert c.instance_id in duel.combat.attackers
        assert duel.game.phase == Phase.COMBAT_ATTACKERS

    def test_tapped_creature_cannot_attack(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        c = _place_creature_on_battlefield(duel, 0, "Tapped")
        c.tapped = True

        with pytest.raises(ValueError, match="already tapped"):
            declare_attackers(duel, [c.instance_id])

    def test_non_creature_cannot_attack(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        land = CardInstance(name="Forest", type_line="Basic Land — Forest", is_land=True)
        duel.game.players[0].battlefield.append(land)

        with pytest.raises(ValueError, match="not a creature"):
            declare_attackers(duel, [land.instance_id])

    def test_empty_attackers(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        declare_attackers(duel, [])
        assert duel.combat is not None
        assert duel.combat.attackers == []


# ---------------------------------------------------------------------------
# Tests: declare_blockers
# ---------------------------------------------------------------------------


class TestDeclareBlockers:
    def test_valid_blocker_assigned(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        attacker = _place_creature_on_battlefield(duel, 0, "Attacker", 3, 3)
        blocker = _place_creature_on_battlefield(duel, 1, "Blocker", 2, 4)

        declare_attackers(duel, [attacker.instance_id])
        declare_blockers(duel, {attacker.instance_id: [blocker.instance_id]})

        assert duel.combat is not None
        assert duel.combat.blockers[attacker.instance_id] == [blocker.instance_id]
        assert duel.game.phase == Phase.COMBAT_BLOCKERS

    def test_cannot_block_without_combat(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        with pytest.raises(ValueError, match="No combat state"):
            declare_blockers(duel, {})

    def test_tapped_creature_cannot_block(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        attacker = _place_creature_on_battlefield(duel, 0, "Atk")
        blocker = _place_creature_on_battlefield(duel, 1, "Blk")
        blocker.tapped = True

        declare_attackers(duel, [attacker.instance_id])
        with pytest.raises(ValueError, match="tapped"):
            declare_blockers(duel, {attacker.instance_id: [blocker.instance_id]})

    def test_double_block_rejected_v1(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        attacker = _place_creature_on_battlefield(duel, 0, "Atk")
        b1 = _place_creature_on_battlefield(duel, 1, "Blk1")
        b2 = _place_creature_on_battlefield(duel, 1, "Blk2")

        declare_attackers(duel, [attacker.instance_id])
        with pytest.raises(ValueError, match="only one blocker"):
            declare_blockers(duel, {attacker.instance_id: [b1.instance_id, b2.instance_id]})


# ---------------------------------------------------------------------------
# Tests: resolve_combat
# ---------------------------------------------------------------------------


class TestResolveCombat:
    def test_unblocked_damage_to_life(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        attacker = _place_creature_on_battlefield(duel, 0, "Unblocked", 5, 5)

        declare_attackers(duel, [attacker.instance_id])
        declare_blockers(duel, {})
        resolve_combat(duel)

        assert duel.game.players[1].life == 40 - 5
        # Attacker survives
        assert any(c.instance_id == attacker.instance_id for c in duel.game.players[0].battlefield)
        assert duel.game.phase == Phase.MAIN2

    def test_blocked_mutual_destruction(self):
        """Both creatures die when power >= opponent toughness."""
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        attacker = _place_creature_on_battlefield(duel, 0, "Atk", 3, 3)
        blocker = _place_creature_on_battlefield(duel, 1, "Blk", 3, 3)

        declare_attackers(duel, [attacker.instance_id])
        declare_blockers(duel, {attacker.instance_id: [blocker.instance_id]})
        resolve_combat(duel)

        # Both should be in graveyard
        assert any(c.instance_id == attacker.instance_id for c in duel.game.players[0].graveyard)
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].graveyard)
        # Neither on battlefield
        assert not any(
            c.instance_id == attacker.instance_id for c in duel.game.players[0].battlefield
        )
        assert not any(
            c.instance_id == blocker.instance_id for c in duel.game.players[1].battlefield
        )
        # No damage to player life (blocked)
        assert duel.game.players[1].life == 40

    def test_blocker_survives_if_toughness_exceeds_power(self):
        """Big blocker kills small attacker, blocker survives."""
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        attacker = _place_creature_on_battlefield(duel, 0, "SmallAtk", 2, 2)
        blocker = _place_creature_on_battlefield(duel, 1, "BigBlk", 3, 5)

        declare_attackers(duel, [attacker.instance_id])
        declare_blockers(duel, {attacker.instance_id: [blocker.instance_id]})
        resolve_combat(duel)

        # Blocker deals 3 damage to attacker (3 >= 2 toughness → dies)
        assert any(c.instance_id == attacker.instance_id for c in duel.game.players[0].graveyard)
        # Attacker deals 2 damage to blocker (2 < 5 toughness → survives)
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].battlefield)

    def test_no_combat_raises(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        with pytest.raises(ValueError, match="No combat"):
            resolve_combat(duel)


# ---------------------------------------------------------------------------
# Tests: check_win_condition
# ---------------------------------------------------------------------------


class TestWinCondition:
    def test_life_zero_wins(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        duel.game.players[1].life = 0

        check_win_condition(duel)

        assert duel.game_over is True
        assert duel.winner == 0  # player 0 wins

    def test_negative_life_wins(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        duel.game.players[0].life = -5

        check_win_condition(duel)

        assert duel.game_over is True
        assert duel.winner == 1

    def test_commander_damage_21_wins(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        # Player 1 has taken 21 commander damage from "Big Dragon"
        duel.game.players[1].commander_damage["Big Dragon"] = 21

        check_win_condition(duel)

        assert duel.game_over is True
        assert duel.winner == 0

    def test_commander_damage_tracked_during_combat(self):
        """Unblocked commander attacks track commander damage on defender."""
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        cmd = _place_creature_on_battlefield(duel, 0, "CmdDragon", 7, 7, is_commander=True)

        declare_attackers(duel, [cmd.instance_id])
        declare_blockers(duel, {})
        resolve_combat(duel)

        assert duel.game.players[1].commander_damage.get("CmdDragon", 0) == 7
        assert duel.game.players[1].life == 40 - 7

    def test_no_win_at_positive_life(self):
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        duel.game.players[0].life = 1
        duel.game.players[1].life = 1

        check_win_condition(duel)

        assert duel.game_over is False
        assert duel.winner is None


# ---------------------------------------------------------------------------
# Edge case tests
# ---------------------------------------------------------------------------


class TestCombatEdgeCases:
    def test_combat_with_no_creatures_on_battlefield(self):
        """Declaring zero attackers creates combat state but deals no damage."""
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))

        declare_attackers(duel, [])
        declare_blockers(duel, {})
        resolve_combat(duel)

        assert duel.game.players[0].life == 40
        assert duel.game.players[1].life == 40
        assert duel.game.phase == Phase.MAIN2

    def test_multiple_attackers_unblocked(self):
        """Multiple unblocked attackers each deal damage."""
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        c1 = _place_creature_on_battlefield(duel, 0, "Atk1", 3, 3)
        c2 = _place_creature_on_battlefield(duel, 0, "Atk2", 2, 2)

        declare_attackers(duel, [c1.instance_id, c2.instance_id])
        declare_blockers(duel, {})
        resolve_combat(duel)

        assert duel.game.players[1].life == 40 - 5  # 3 + 2


class TestFullGameSimulation:
    def test_multi_turn_full_game(self):
        """Simulate multiple turns alternating between players."""
        duel = initialize_duel(_make_deck(30, "A"), _make_deck(30, "B"), rng=random.Random(42))

        for _ in range(6):
            if duel.game_over:
                break
            advance_turn(duel)

        # After 6 advances: should be on turn 7 (started at 1 + 6 advances)
        assert duel.game.turn == 7
        # Active player alternates: 0->1->0->1->0->1->0
        assert duel.game.active_player == 0

    def test_combat_then_advance_clears_combat_state(self):
        """After combat resolves, advance_turn resets for next player."""
        duel = initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))
        c = _place_creature_on_battlefield(duel, 0, "Attacker", 2, 2)

        declare_attackers(duel, [c.instance_id])
        declare_blockers(duel, {})
        resolve_combat(duel)

        assert duel.combat is None
        assert duel.game.phase == Phase.MAIN2

        advance_turn(duel)
        assert duel.game.active_player == 1
        assert duel.game.phase == Phase.MAIN1

    def test_empty_library_does_not_crash(self):
        """A player with an empty library can still take a turn (no draw)."""
        duel = initialize_duel(_make_deck(10, "A"), _make_deck(10, "B"), rng=random.Random(42))
        # Empty out library
        duel.game.players[1].library.clear()

        # advance_turn should handle empty library gracefully
        advance_turn(duel)
        assert duel.game.active_player == 1
        # Hand size stays the same (no card drawn)
        # No crash is the key assertion
