"""Tests for mana pool emptying on phase transitions — F218-T11.

MTG Rule 500.4: When a step or phase ends, any unused mana left in a
player's mana pool empties.  These tests verify that _transition_phase
drains both players' pools on every phase change and that the drain is
skipped when mana_enabled is False.
"""

import random

from src.decks.duel_engine import (
    _transition_phase,
    declare_attackers,
    declare_blockers,
    initialize_duel,
    resolve_combat,
)
from src.decks.game_state import Phase


def _creature_deck():
    """Deck with lands and creatures for combat tests."""
    return [
        {"name": "Mountain", "type_line": "Basic Land - Mountain", "quantity": 15},
        {
            "name": "Goblin",
            "type_line": "Creature - Goblin",
            "mana_cost": "{R}",
            "power": "2",
            "toughness": "1",
            "oracle_text": "Haste",
            "quantity": 15,
        },
    ]


def _make_duel(*, mana_enabled: bool = True):
    """Create a duel with mana enabled/disabled, seeded RNG."""
    rng = random.Random(42)
    state = initialize_duel(
        _creature_deck(),
        _creature_deck(),
        rng=rng,
        enable_mana=mana_enabled,
    )
    return state


def _add_mana(state, player_idx: int, color: str = "R", amount: int = 3):
    """Directly inject mana into a player's pool for testing."""
    pool = state.game.players[player_idx].mana_pool
    pool[color] = pool.get(color, 0) + amount


def _total_mana(state, player_idx: int) -> int:
    """Sum all mana in a player's pool."""
    return sum(state.game.players[player_idx].mana_pool.values())


class TestManaEmptiesOnPhaseTransition:
    """Mana pool drains when moving between phases."""

    def test_mana_empties_on_phase_to_combat(self):
        """Tapping lands in MAIN1, then transitioning to combat empties pool."""
        state = _make_duel(mana_enabled=True)
        state.game.phase = Phase.MAIN1  # already MAIN1, but be explicit

        # Give player 0 some mana
        _add_mana(state, 0, "R", 3)
        assert _total_mana(state, 0) == 3

        # Transition to combat
        _transition_phase(state, Phase.COMBAT_ATTACKERS)

        assert state.game.phase == Phase.COMBAT_ATTACKERS
        assert _total_mana(state, 0) == 0

    def test_mana_available_within_same_phase(self):
        """Mana stays available if the phase doesn't change."""
        state = _make_duel(mana_enabled=True)
        state.game.phase = Phase.MAIN1

        _add_mana(state, 0, "R", 5)

        # "Transition" to the same phase — no-op
        _transition_phase(state, Phase.MAIN1)

        # Mana should still be there
        assert _total_mana(state, 0) == 5
        # Phase unchanged
        assert state.game.phase == Phase.MAIN1

    def test_mana_empties_combat_to_main2(self):
        """After combat, transitioning to MAIN2 empties the pool."""
        state = _make_duel(mana_enabled=True)
        state.game.phase = Phase.COMBAT_DAMAGE

        _add_mana(state, 0, "R", 2)
        _add_mana(state, 1, "R", 4)

        _transition_phase(state, Phase.MAIN2)

        assert state.game.phase == Phase.MAIN2
        assert _total_mana(state, 0) == 0
        assert _total_mana(state, 1) == 0

    def test_mana_disabled_no_drain(self):
        """With mana_enabled=False, phase transitions don't drain pools."""
        state = _make_duel(mana_enabled=False)
        state.game.phase = Phase.MAIN1

        _add_mana(state, 0, "R", 3)
        _add_mana(state, 1, "R", 2)

        _transition_phase(state, Phase.COMBAT_ATTACKERS)

        # Phase changed but mana untouched
        assert state.game.phase == Phase.COMBAT_ATTACKERS
        assert _total_mana(state, 0) == 3
        assert _total_mana(state, 1) == 2

    def test_both_players_drained_on_transition(self):
        """Both players' pools are emptied on a single phase transition."""
        state = _make_duel(mana_enabled=True)
        state.game.phase = Phase.MAIN1

        _add_mana(state, 0, "R", 5)
        _add_mana(state, 1, "R", 7)

        assert _total_mana(state, 0) == 5
        assert _total_mana(state, 1) == 7

        _transition_phase(state, Phase.COMBAT_ATTACKERS)

        assert _total_mana(state, 0) == 0
        assert _total_mana(state, 1) == 0

    def test_mana_persists_if_no_phase_change(self):
        """Calling _transition_phase with current phase is a no-op."""
        state = _make_duel(mana_enabled=True)
        state.game.phase = Phase.COMBAT_BLOCKERS

        _add_mana(state, 0, "R", 4)

        _transition_phase(state, Phase.COMBAT_BLOCKERS)

        assert _total_mana(state, 0) == 4

    def test_full_turn_cycle_drains(self):
        """Walk through a full turn: MAIN1 -> COMBAT -> MAIN2, verifying drains."""
        state = _make_duel(mana_enabled=True)
        state.game.phase = Phase.MAIN1

        # Add mana in MAIN1
        _add_mana(state, 0, "R", 3)
        assert _total_mana(state, 0) == 3

        # Transition to COMBAT_ATTACKERS — drains
        _transition_phase(state, Phase.COMBAT_ATTACKERS)
        assert _total_mana(state, 0) == 0

        # Add mana mid-combat (e.g., from an instant)
        _add_mana(state, 0, "R", 2)
        assert _total_mana(state, 0) == 2

        # Transition to COMBAT_BLOCKERS — drains
        _transition_phase(state, Phase.COMBAT_BLOCKERS)
        assert _total_mana(state, 0) == 0

        # Add mana again
        _add_mana(state, 0, "R", 1)

        # Transition to COMBAT_DAMAGE — drains
        _transition_phase(state, Phase.COMBAT_DAMAGE)
        assert _total_mana(state, 0) == 0

        # Transition to MAIN2 — drains (pool already empty, still works)
        _transition_phase(state, Phase.MAIN2)
        assert _total_mana(state, 0) == 0
        assert state.game.phase == Phase.MAIN2


class TestPhaseTransitionLogging:
    """Phase transitions are recorded in the action log."""

    def test_phase_logged(self):
        """A phase_transition entry appears in the action log."""
        state = _make_duel(mana_enabled=True)
        log_count_before = len(state.game.action_log)

        _transition_phase(state, Phase.COMBAT_ATTACKERS)

        new_logs = state.game.action_log[log_count_before:]
        phase_logs = [e for e in new_logs if e.action_type == "phase_transition"]
        assert len(phase_logs) == 1
        assert "main1" in phase_logs[0].details.lower()
        assert "combat_attackers" in phase_logs[0].details.lower()

    def test_no_log_on_same_phase(self):
        """No log entry when phase doesn't actually change."""
        state = _make_duel(mana_enabled=True)
        log_count_before = len(state.game.action_log)

        _transition_phase(state, Phase.MAIN1)  # same phase

        new_logs = state.game.action_log[log_count_before:]
        phase_logs = [e for e in new_logs if e.action_type == "phase_transition"]
        assert len(phase_logs) == 0


class TestCombatPhaseDrainsViaDuelEngine:
    """Verify that the actual duel engine functions drain mana via _transition_phase."""

    def test_declare_attackers_drains_mana(self):
        """declare_attackers transitions phase and empties pools."""
        state = _make_duel(mana_enabled=True)
        state.game.phase = Phase.MAIN1

        _add_mana(state, 0, "R", 3)

        # Declare no attackers (simplest path)
        declare_attackers(state, [])

        assert state.game.phase == Phase.COMBAT_ATTACKERS
        assert _total_mana(state, 0) == 0

    def test_declare_blockers_drains_mana(self):
        """declare_blockers transitions phase and empties pools."""
        state = _make_duel(mana_enabled=True)

        # First declare attackers (empty)
        declare_attackers(state, [])

        # Add mana after attackers declared
        _add_mana(state, 1, "R", 2)

        # Declare no blockers
        declare_blockers(state, {})

        assert state.game.phase == Phase.COMBAT_BLOCKERS
        assert _total_mana(state, 1) == 0

    def test_resolve_combat_drains_to_main2(self):
        """resolve_combat transitions to MAIN2, emptying pools."""
        state = _make_duel(mana_enabled=True)

        # Set up minimal combat state
        declare_attackers(state, [])
        declare_blockers(state, {})

        # Add mana before resolving
        _add_mana(state, 0, "R", 5)
        _add_mana(state, 1, "R", 3)

        resolve_combat(state)

        assert state.game.phase == Phase.MAIN2
        assert _total_mana(state, 0) == 0
        assert _total_mana(state, 1) == 0
