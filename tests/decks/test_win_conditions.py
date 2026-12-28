"""Tests for win conditions: poison, decked out, infect, toxic.

Covers F218-T10: Global Win Conditions — Poison, Decked Out, Infect.
"""

from __future__ import annotations

from src.decks.duel_engine import (
    DuelState,
    advance_turn,
    check_win_condition,
    declare_attackers,
    declare_blockers,
    resolve_combat,
)
from src.decks.game_state import CardInstance, GameState, Phase, PlayerState

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_card(
    name: str = "Bear",
    power: str = "2",
    toughness: str = "2",
    type_line: str = "Creature",
    keywords: set[str] | None = None,
    oracle_text: str | None = None,
    is_commander: bool = False,
) -> CardInstance:
    ci = CardInstance(
        name=name,
        power=power,
        toughness=toughness,
        type_line=type_line,
        cmc=2,
        is_land=False,
        is_commander=is_commander,
        card_data={"oracle_text": oracle_text or ""},
    )
    ci.keywords = keywords or set()
    return ci


def _make_duel(
    p0_life: int = 20,
    p1_life: int = 20,
    p0_poison: int = 0,
    p1_poison: int = 0,
    p0_battlefield: list[CardInstance] | None = None,
    p1_battlefield: list[CardInstance] | None = None,
    p0_library: list[CardInstance] | None = None,
    p1_library: list[CardInstance] | None = None,
    active_player: int = 0,
) -> DuelState:
    game = GameState(
        players=[
            PlayerState(
                life=p0_life,
                poison=p0_poison,
                battlefield=p0_battlefield or [],
                library=p0_library
                if p0_library is not None
                else [_make_card(name=f"Card{i}") for i in range(10)],
            ),
            PlayerState(
                life=p1_life,
                poison=p1_poison,
                battlefield=p1_battlefield or [],
                library=p1_library
                if p1_library is not None
                else [_make_card(name=f"Card{i}") for i in range(10)],
            ),
        ],
        turn=1,
        active_player=active_player,
        phase=Phase.MAIN1,
    )
    return DuelState(game=game)


# ---------------------------------------------------------------------------
# Poison win condition
# ---------------------------------------------------------------------------


class TestPoisonWinCondition:
    def test_poison_10_loses(self):
        """Player with 10 poison counters loses."""
        state = _make_duel(p0_poison=10)
        result = check_win_condition(state)
        assert result.game_over is True
        assert result.winner == 1  # opponent wins

    def test_poison_9_survives(self):
        """Player with 9 poison counters does NOT lose."""
        state = _make_duel(p0_poison=9)
        result = check_win_condition(state)
        assert result.game_over is False
        assert result.winner is None

    def test_poison_above_10_loses(self):
        """Player with more than 10 poison counters also loses."""
        state = _make_duel(p1_poison=15)
        result = check_win_condition(state)
        assert result.game_over is True
        assert result.winner == 0  # player 0 wins


# ---------------------------------------------------------------------------
# Infect in combat
# ---------------------------------------------------------------------------


class TestInfectCombat:
    def test_infect_deals_poison_not_life(self):
        """Infect creature deals poison instead of life loss to defending player."""
        attacker = _make_card(name="Infect Creature", power="3", toughness="3", keywords={"infect"})
        state = _make_duel(
            p0_battlefield=[attacker],
            active_player=0,
        )
        state.game.phase = Phase.COMBAT_BEGIN

        # Declare attack, no blockers, resolve
        state = declare_attackers(state, [attacker.instance_id])
        state = declare_blockers(state, {})
        state = resolve_combat(state)

        # Defending player (1) should have 3 poison, life unchanged at 20
        assert state.game.players[1].poison == 3
        assert state.game.players[1].life == 20

    def test_infect_gives_minus_counters_to_creatures(self):
        """Infect creature deals -1/-1 counters to blocking creatures."""
        attacker = _make_card(name="Infect Attacker", power="2", toughness="2", keywords={"infect"})
        blocker = _make_card(name="Big Blocker", power="1", toughness="4")
        state = _make_duel(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            active_player=0,
        )
        state.game.phase = Phase.COMBAT_BEGIN

        state = declare_attackers(state, [attacker.instance_id])
        state = declare_blockers(state, {attacker.instance_id: [blocker.instance_id]})
        state = resolve_combat(state)

        # Blocker should have -1/-1 counters (2 from the 2-power infect creature)
        # Blocker survives (4 toughness - 2 = effective 2)
        assert blocker.counters.get("-1/-1", 0) == 2
        # Defending player should NOT have poison (creature was blocked)
        assert state.game.players[1].poison == 0

    def test_infect_lethal_to_creature_via_counters(self):
        """Infect creature with enough power destroys blocker via -1/-1 counters."""
        attacker = _make_card(name="Infect Killer", power="3", toughness="3", keywords={"infect"})
        blocker = _make_card(name="Small Blocker", power="1", toughness="2")
        state = _make_duel(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            active_player=0,
        )
        state.game.phase = Phase.COMBAT_BEGIN

        state = declare_attackers(state, [attacker.instance_id])
        state = declare_blockers(state, {attacker.instance_id: [blocker.instance_id]})
        state = resolve_combat(state)

        # Blocker should be destroyed (moved to graveyard)
        blocker_on_bf = [c for c in state.game.players[1].battlefield if c.name == "Small Blocker"]
        assert len(blocker_on_bf) == 0
        blocker_in_gy = [c for c in state.game.players[1].graveyard if c.name == "Small Blocker"]
        assert len(blocker_in_gy) == 1


# ---------------------------------------------------------------------------
# Toxic in combat
# ---------------------------------------------------------------------------


class TestToxicCombat:
    def test_toxic_deals_damage_and_poison(self):
        """Toxic creature deals normal damage AND 1 poison."""
        attacker = _make_card(name="Toxic Creature", power="2", toughness="2", keywords={"toxic"})
        state = _make_duel(
            p0_battlefield=[attacker],
            active_player=0,
        )
        state.game.phase = Phase.COMBAT_BEGIN

        state = declare_attackers(state, [attacker.instance_id])
        state = declare_blockers(state, {})
        state = resolve_combat(state)

        # Player 1 takes 2 life damage AND gets 1 poison
        assert state.game.players[1].life == 18
        assert state.game.players[1].poison == 1


# ---------------------------------------------------------------------------
# Decked out
# ---------------------------------------------------------------------------


class TestDeckedOut:
    def test_decked_out_on_draw(self):
        """Player with empty library loses when trying to draw."""
        state = _make_duel(
            p0_library=[],  # Player 0 has empty library
            active_player=1,  # Player 1 is active, so advance_turn will switch to 0
        )
        result = advance_turn(state)
        # Player 0 tried to draw from empty library — loses
        assert result.game_over is True
        assert result.winner == 1

    def test_decked_out_does_not_crash(self):
        """Decked out sets game_over properly without exceptions."""
        state = _make_duel(
            p1_library=[],
            active_player=0,  # Will switch to player 1
        )
        result = advance_turn(state)
        assert result.game_over is True
        assert result.winner == 0
        assert result.game.game_over is True


# ---------------------------------------------------------------------------
# Existing win conditions still work
# ---------------------------------------------------------------------------


class TestExistingWinConditions:
    def test_life_zero_still_works(self):
        """Life <= 0 still triggers a loss."""
        state = _make_duel(p0_life=0)
        result = check_win_condition(state)
        assert result.game_over is True
        assert result.winner == 1

    def test_commander_damage_still_works(self):
        """Commander damage >= 21 still triggers a loss."""
        state = _make_duel()
        state.game.players[0].commander_damage["Enemy Commander"] = 21
        result = check_win_condition(state)
        assert result.game_over is True
        assert result.winner == 1

    def test_multiple_loss_conditions_priority(self):
        """When both life=0 and poison=10, life check wins (checked first)."""
        state = _make_duel(p0_life=0, p0_poison=10)
        result = check_win_condition(state)
        assert result.game_over is True
        assert result.winner == 1
        # Verify the log mentions life, not poison
        game_over_logs = [r for r in result.game.action_log if r.action_type == "game_over"]
        assert len(game_over_logs) == 1
        assert "life" in game_over_logs[0].details.lower()
