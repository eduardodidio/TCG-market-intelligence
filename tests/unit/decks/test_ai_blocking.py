"""Tests for AI blocking and opponent-aware duel decisions."""

from __future__ import annotations

from src.decks.ai_player import AIPlayer
from src.decks.game_state import CardInstance, GameState, Phase, PlayerState

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _creature(
    name: str,
    power: int,
    toughness: int,
    *,
    instance_id: str | None = None,
    is_commander: bool = False,
    tapped: bool = False,
    cmc: int = 0,
) -> CardInstance:
    """Create a creature CardInstance for tests."""
    return CardInstance(
        instance_id=instance_id or name.lower().replace(" ", "_"),
        name=name,
        type_line="Creature — Test",
        power=str(power),
        toughness=str(toughness),
        is_commander=is_commander,
        tapped=tapped,
        cmc=cmc,
    )


def _land(name: str = "Forest", instance_id: str | None = None) -> CardInstance:
    return CardInstance(
        instance_id=instance_id or name.lower().replace(" ", "_"),
        name=name,
        type_line="Basic Land — Forest",
        is_land=True,
    )


def _two_player_state(
    p0_battlefield: list[CardInstance] | None = None,
    p1_battlefield: list[CardInstance] | None = None,
    p0_life: int = 40,
    p1_life: int = 40,
    p0_hand: list[CardInstance] | None = None,
) -> GameState:
    """Create a two-player GameState for duel tests."""
    p0 = PlayerState(
        life=p0_life,
        battlefield=p0_battlefield or [],
        hand=p0_hand or [],
    )
    p1 = PlayerState(
        life=p1_life,
        battlefield=p1_battlefield or [],
    )
    return GameState(
        players=[p0, p1],
        turn=3,
        phase=Phase.COMBAT_BLOCKERS,
    )


# ---------------------------------------------------------------------------
# evaluate_board_threat
# ---------------------------------------------------------------------------


class TestEvaluateBoardThreat:
    def test_empty_board_returns_zero(self):
        ai = AIPlayer()
        opponent = PlayerState()
        assert ai.evaluate_board_threat(opponent) == 0

    def test_single_creature(self):
        ai = AIPlayer()
        opponent = PlayerState(battlefield=[_creature("Bear", 2, 2)])
        assert ai.evaluate_board_threat(opponent) == 2

    def test_multiple_creatures_sum_power(self):
        ai = AIPlayer()
        opponent = PlayerState(
            battlefield=[
                _creature("Bear", 2, 2),
                _creature("Dragon", 5, 5),
                _creature("Elf", 1, 1),
            ]
        )
        assert ai.evaluate_board_threat(opponent) == 8

    def test_non_creatures_ignored(self):
        ai = AIPlayer()
        land = _land("Forest")
        rock = CardInstance(instance_id="rock", name="Sol Ring", type_line="Artifact", cmc=1)
        creature = _creature("Bear", 2, 2)
        opponent = PlayerState(battlefield=[land, rock, creature])
        assert ai.evaluate_board_threat(opponent) == 2


# ---------------------------------------------------------------------------
# plan_blocks
# ---------------------------------------------------------------------------


class TestPlanBlocks:
    def test_no_attackers_returns_empty(self):
        ai = AIPlayer()
        state = _two_player_state(
            p0_battlefield=[_creature("Bear", 2, 2)],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=[])
        assert result == {}

    def test_no_blockers_returns_empty(self):
        ai = AIPlayer()
        attacker = _creature("Dragon", 5, 5, instance_id="dragon")
        state = _two_player_state(
            p0_battlefield=[],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["dragon"])
        assert result == {}

    def test_favorable_block_blocker_survives(self):
        """Blocker toughness > attacker power -> block (blocker survives)."""
        ai = AIPlayer()
        attacker = _creature("Bear", 2, 2, instance_id="bear")
        blocker = _creature("Wall", 0, 5, instance_id="wall")
        state = _two_player_state(
            p0_battlefield=[blocker],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["bear"])
        assert "bear" in result
        assert result["bear"] == ["wall"]

    def test_favorable_trade_blocker_kills_attacker(self):
        """Blocker power >= attacker toughness -> block (trade)."""
        ai = AIPlayer()
        attacker = _creature("Bear", 2, 2, instance_id="bear")
        blocker = _creature("Knight", 2, 2, instance_id="knight")
        state = _two_player_state(
            p0_battlefield=[blocker],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["bear"])
        assert "bear" in result
        assert result["bear"] == ["knight"]

    def test_unfavorable_no_block_small_attacker(self):
        """Small attacker (power < 4), blocker can't kill and doesn't survive -> skip."""
        ai = AIPlayer()
        # 1/1 attacker: blocker is 0/1 (can't kill, doesn't survive since toughness == power)
        attacker = _creature("Token", 1, 1, instance_id="token")
        blocker = _creature("Myr", 0, 1, instance_id="myr")
        state = _two_player_state(
            p0_battlefield=[blocker],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["token"])
        # Blocker toughness (1) == attacker power (1), not >, so "survives" heuristic doesn't fire.
        # Blocker power (0) < attacker toughness (1), so "kills" heuristic doesn't fire.
        # Attacker power (1) < 4, so "significant damage" doesn't fire.
        # Score = 0 -> no block.
        assert result == {}

    def test_block_big_attacker_to_prevent_damage(self):
        """Attacker power >= 4 triggers significant damage heuristic."""
        ai = AIPlayer()
        attacker = _creature("Dragon", 5, 5, instance_id="dragon")
        # 1/1 blocker: can't kill dragon, doesn't survive, but dragon is big
        blocker = _creature("Soldier", 1, 1, instance_id="soldier")
        state = _two_player_state(
            p0_battlefield=[blocker],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["dragon"])
        assert "dragon" in result
        assert result["dragon"] == ["soldier"]

    def test_commander_not_used_as_blocker_unless_lethal(self):
        """Commander should not be assigned as blocker unless lethal damage incoming."""
        ai = AIPlayer()
        attacker = _creature("Bear", 2, 2, instance_id="bear")
        commander = _creature("Commander", 3, 3, instance_id="commander", is_commander=True)
        state = _two_player_state(
            p0_battlefield=[commander],
            p1_battlefield=[attacker],
            p0_life=40,  # Not lethal
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["bear"])
        # Total attack = 2, life = 40, not lethal -> commander should not block
        assert result == {}

    def test_commander_blocks_when_lethal(self):
        """Commander SHOULD block if lethal damage is incoming."""
        ai = AIPlayer()
        attacker = _creature("Dragon", 5, 5, instance_id="dragon")
        commander = _creature("Commander", 3, 3, instance_id="commander", is_commander=True)
        state = _two_player_state(
            p0_battlefield=[commander],
            p1_battlefield=[attacker],
            p0_life=5,  # Lethal!
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["dragon"])
        assert "dragon" in result
        assert result["dragon"] == ["commander"]

    def test_each_blocker_used_only_once(self):
        """Each blocker should be assigned to at most one attacker."""
        ai = AIPlayer()
        attacker1 = _creature("Bear1", 2, 2, instance_id="bear1")
        attacker2 = _creature("Bear2", 2, 2, instance_id="bear2")
        blocker = _creature("Wall", 0, 5, instance_id="wall")
        state = _two_player_state(
            p0_battlefield=[blocker],
            p1_battlefield=[attacker1, attacker2],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["bear1", "bear2"])
        # Only one blocker, should block one attacker at most
        all_blockers = [b for blockers in result.values() for b in blockers]
        assert len(all_blockers) <= 1

    def test_tapped_creatures_cannot_block(self):
        """Tapped creatures should not be used as blockers."""
        ai = AIPlayer()
        attacker = _creature("Bear", 2, 2, instance_id="bear")
        blocker = _creature("Wall", 0, 5, instance_id="wall", tapped=True)
        state = _two_player_state(
            p0_battlefield=[blocker],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["bear"])
        assert result == {}


# ---------------------------------------------------------------------------
# plan_duel_turn
# ---------------------------------------------------------------------------


class TestPlanDuelTurn:
    def test_plays_land_and_spells(self):
        """plan_duel_turn should behave like plan_turn for basic difficulty."""
        ai = AIPlayer(difficulty="basic")
        land = _land("Forest", instance_id="forest1")
        spell = CardInstance(
            instance_id="llanowar",
            name="Llanowar Elves",
            type_line="Creature — Elf Druid",
            power="1",
            toughness="1",
            cmc=1,
        )
        state = _two_player_state(p0_hand=[land, spell])
        # Put some lands on battlefield for mana
        state.players[0].battlefield = [_land("Forest", instance_id="f_bf")]
        state.phase = Phase.MAIN1

        plan = ai.plan_duel_turn(state, player_idx=0)

        actions = [d.action for d in plan.decisions]
        assert "play_land" in actions


# ---------------------------------------------------------------------------
# execute_duel_turn
# ---------------------------------------------------------------------------


class TestExecuteDuelTurn:
    def test_returns_decisions_with_attacks(self):
        """execute_duel_turn should return attack decisions."""
        ai = AIPlayer()
        # Creature already on battlefield
        creature = _creature("Bear", 2, 2, instance_id="bear")
        land = _land("Forest", instance_id="f1")
        state = _two_player_state(
            p0_battlefield=[creature, land],
        )
        state.phase = Phase.MAIN1

        decisions = ai.execute_duel_turn(state, player_idx=0)

        attack_decisions = [d for d in decisions if d.action == "attack"]
        assert len(attack_decisions) == 1
        assert attack_decisions[0].card_id == "bear"

    def test_does_not_call_next_turn(self):
        """execute_duel_turn should NOT advance the turn counter."""
        ai = AIPlayer()
        land = _land("Forest", instance_id="f1")
        state = _two_player_state(p0_battlefield=[land])
        state.turn = 5
        state.phase = Phase.MAIN1

        ai.execute_duel_turn(state, player_idx=0)

        # Turn should remain the same (duel engine handles advancement)
        assert state.turn == 5
