"""Tests for combat fixes: summoning sickness, defender, trample overflow.

F218-T05: Enforces summoning sickness, defender keyword, and correct
trample damage overflow to the defending player.
"""

from __future__ import annotations

import uuid

import pytest

from src.decks.game_state import CardInstance, GameState, Phase, PlayerState

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_duel_state(
    p0_battlefield: list[CardInstance] | None = None,
    p1_battlefield: list[CardInstance] | None = None,
    p0_life: int = 20,
    p1_life: int = 20,
    turn: int = 2,
    active_player: int = 0,
):
    """Create a minimal DuelState for testing."""
    from src.decks.duel_engine import DuelState

    game = GameState(
        players=[
            PlayerState(life=p0_life, battlefield=p0_battlefield or []),
            PlayerState(life=p1_life, battlefield=p1_battlefield or []),
        ],
        turn=turn,
        active_player=active_player,
        phase=Phase.COMBAT_BEGIN,
    )
    return DuelState(game=game)


def _creature(
    name: str = "Bear",
    power: str = "2",
    toughness: str = "2",
    instance_id: str | None = None,
    keywords: set[str] | None = None,
    entered_turn: int = 0,
) -> CardInstance:
    """Create a minimal creature CardInstance."""
    return CardInstance(
        instance_id=instance_id or str(uuid.uuid4())[:8],
        name=name,
        type_line="Creature",
        power=power,
        toughness=toughness,
        keywords=keywords or set(),
        entered_turn=entered_turn,
    )


# ---------------------------------------------------------------------------
# 1. Summoning Sickness
# ---------------------------------------------------------------------------


class TestSummoningSickness:
    def test_summoning_sickness_blocks_attack(self):
        """Creature that entered this turn cannot attack."""
        from src.decks.duel_engine import declare_attackers

        c = _creature(name="Newbie", instance_id="new1", entered_turn=2)
        state = _make_duel_state(p0_battlefield=[c], turn=2)

        with pytest.raises(ValueError, match="summoning sickness"):
            declare_attackers(state, ["new1"])

    def test_haste_bypasses_sickness(self):
        """Creature with haste can attack on the turn it entered."""
        from src.decks.duel_engine import declare_attackers

        c = _creature(
            name="Hasty",
            instance_id="hst1",
            entered_turn=2,
            keywords={"haste"},
        )
        blocker = _creature(name="Wall", instance_id="wall1")
        state = _make_duel_state(p0_battlefield=[c], p1_battlefield=[blocker], turn=2)

        result = declare_attackers(state, ["hst1"])
        assert "hst1" in result.combat.attackers

    def test_no_sickness_on_subsequent_turns(self):
        """Creature that entered on a previous turn can attack."""
        from src.decks.duel_engine import declare_attackers

        c = _creature(name="Veteran", instance_id="vet1", entered_turn=1)
        state = _make_duel_state(p0_battlefield=[c], turn=2)

        result = declare_attackers(state, ["vet1"])
        assert "vet1" in result.combat.attackers

    def test_entered_turn_zero_can_always_attack(self):
        """Cards with entered_turn=0 (legacy/default) can always attack."""
        from src.decks.duel_engine import declare_attackers

        c = _creature(name="OldCard", instance_id="old1", entered_turn=0)
        state = _make_duel_state(p0_battlefield=[c], turn=1)

        # entered_turn=0, current turn=1 => 0 < 1 => no sickness
        result = declare_attackers(state, ["old1"])
        assert "old1" in result.combat.attackers

    def test_sickness_does_not_prevent_blocking(self):
        """Summoning sickness does NOT prevent a creature from blocking."""
        from src.decks.duel_engine import declare_attackers, declare_blockers

        attacker = _creature(name="Attacker", instance_id="atk1", entered_turn=0)
        blocker = _creature(name="FreshBlocker", instance_id="blk1", entered_turn=2)
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            turn=2,
        )

        state = declare_attackers(state, ["atk1"])
        # Blocking should work fine even with summoning sickness
        state = declare_blockers(state, {"atk1": ["blk1"]})
        assert state.combat.blockers == {"atk1": ["blk1"]}

    def test_vigilance_plus_sickness_still_cannot_attack(self):
        """Creature with vigilance + summoning sickness still cannot attack."""
        from src.decks.duel_engine import declare_attackers

        c = _creature(
            name="VigilantNewbie",
            instance_id="vig1",
            entered_turn=3,
            keywords={"vigilance"},
        )
        state = _make_duel_state(p0_battlefield=[c], turn=3)

        with pytest.raises(ValueError, match="summoning sickness"):
            declare_attackers(state, ["vig1"])


# ---------------------------------------------------------------------------
# 2. Defender
# ---------------------------------------------------------------------------


class TestDefender:
    def test_defender_cannot_attack(self):
        """Creature with defender keyword cannot be declared as attacker."""
        from src.decks.duel_engine import declare_attackers

        c = _creature(
            name="Wall of Stone",
            instance_id="def1",
            keywords={"defender"},
        )
        state = _make_duel_state(p0_battlefield=[c], turn=5)

        with pytest.raises(ValueError, match="defender"):
            declare_attackers(state, ["def1"])

    def test_defender_can_still_block(self):
        """Creature with defender can still be assigned as a blocker."""
        from src.decks.duel_engine import declare_attackers, declare_blockers

        attacker = _creature(name="Attacker", instance_id="atk1")
        wall = _creature(
            name="Wall",
            instance_id="wall1",
            keywords={"defender"},
            power="0",
            toughness="5",
        )
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[wall],
            turn=5,
        )

        state = declare_attackers(state, ["atk1"])
        state = declare_blockers(state, {"atk1": ["wall1"]})
        assert state.combat.blockers == {"atk1": ["wall1"]}

    def test_sickness_plus_defender_both_checked(self):
        """Creature with sickness+defender rejected (sickness first)."""
        from src.decks.duel_engine import declare_attackers

        c = _creature(
            name="FreshWall",
            instance_id="fw1",
            entered_turn=3,
            keywords={"defender"},
        )
        state = _make_duel_state(p0_battlefield=[c], turn=3)

        with pytest.raises(ValueError, match="summoning sickness"):
            declare_attackers(state, ["fw1"])


# ---------------------------------------------------------------------------
# 3. Trample Overflow
# ---------------------------------------------------------------------------


class TestTrampleOverflow:
    def test_trample_overflow_to_player(self):
        """Trample creature deals excess damage to defending player."""
        from src.decks.duel_engine import declare_attackers, declare_blockers, resolve_combat

        attacker = _creature(
            name="Trampler",
            instance_id="trm1",
            power="5",
            toughness="5",
            keywords={"trample"},
        )
        blocker = _creature(
            name="SmallBlocker",
            instance_id="sblk",
            power="1",
            toughness="2",
        )
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            p1_life=20,
        )

        state = declare_attackers(state, ["trm1"])
        state = declare_blockers(state, {"trm1": ["sblk"]})
        state = resolve_combat(state)

        # 5 power - 2 toughness = 3 trample damage to player
        assert state.game.players[1].life == 17

    def test_trample_excess_after_killing_blocker(self):
        """Trample with multiple blockers: excess after lethal to all goes to player."""
        from src.decks.duel_engine import declare_attackers, declare_blockers, resolve_combat

        attacker = _creature(
            name="BigTrampler",
            instance_id="bt1",
            power="8",
            toughness="8",
            keywords={"trample"},
        )
        blocker1 = _creature(name="Blocker1", instance_id="b1", power="1", toughness="2")
        blocker2 = _creature(name="Blocker2", instance_id="b2", power="1", toughness="3")
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker1, blocker2],
            p1_life=20,
        )

        state = declare_attackers(state, ["bt1"])
        state = declare_blockers(state, {"bt1": ["b1", "b2"]})
        state = resolve_combat(state)

        # 8 power - 2 toughness - 3 toughness = 3 trample damage to player
        assert state.game.players[1].life == 17

    def test_no_trample_no_overflow(self):
        """Non-trample creature does NOT deal excess damage to player."""
        from src.decks.duel_engine import declare_attackers, declare_blockers, resolve_combat

        attacker = _creature(
            name="BigCreature",
            instance_id="bc1",
            power="5",
            toughness="5",
        )
        blocker = _creature(
            name="SmallBlocker",
            instance_id="sb1",
            power="1",
            toughness="2",
        )
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            p1_life=20,
        )

        state = declare_attackers(state, ["bc1"])
        state = declare_blockers(state, {"bc1": ["sb1"]})
        state = resolve_combat(state)

        # No trample — no overflow to player
        assert state.game.players[1].life == 20

    def test_trample_deathtouch_only_1_lethal(self):
        """Trample + deathtouch: only 1 damage needed per blocker, rest tramples."""
        from src.decks.duel_engine import declare_attackers, declare_blockers, resolve_combat

        attacker = _creature(
            name="DeathtouchTrampler",
            instance_id="dt1",
            power="5",
            toughness="5",
            keywords={"trample", "deathtouch"},
        )
        blocker1 = _creature(name="Blocker1", instance_id="db1", power="1", toughness="4")
        blocker2 = _creature(name="Blocker2", instance_id="db2", power="1", toughness="4")
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker1, blocker2],
            p1_life=20,
        )

        state = declare_attackers(state, ["dt1"])
        state = declare_blockers(state, {"dt1": ["db1", "db2"]})
        state = resolve_combat(state)

        # Deathtouch: 1 to each blocker = 2, trample 3 to player
        assert state.game.players[1].life == 17

    def test_trample_lifelink_heals_on_overflow(self):
        """Trample + lifelink: attacker's controller gains life from all damage."""
        from src.decks.duel_engine import declare_attackers, declare_blockers, resolve_combat

        attacker = _creature(
            name="TrampleLink",
            instance_id="tl1",
            power="6",
            toughness="6",
            keywords={"trample", "lifelink"},
        )
        blocker = _creature(
            name="SmallBlocker",
            instance_id="slb",
            power="1",
            toughness="2",
        )
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            p0_life=20,
            p1_life=20,
        )

        state = declare_attackers(state, ["tl1"])
        state = declare_blockers(state, {"tl1": ["slb"]})
        state = resolve_combat(state)

        # 6 power: 2 to blocker, 4 trample to player
        assert state.game.players[1].life == 16
        # Lifelink: controller gains 6 (all damage dealt: 2 to blocker + 4 to player)
        assert state.game.players[0].life == 26

    def test_trample_first_strike_kills_blocker_then_full_damage(self):
        """First strike + trample: kills blocker in FS, full damage to player in regular phase."""
        from src.decks.duel_engine import declare_attackers, declare_blockers, resolve_combat

        attacker = _creature(
            name="FSTramp",
            instance_id="fst1",
            power="4",
            toughness="4",
            keywords={"first_strike", "trample"},
        )
        blocker = _creature(
            name="SmallBlocker",
            instance_id="fsb1",
            power="1",
            toughness="2",
        )
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            p1_life=20,
        )

        state = declare_attackers(state, ["fst1"])
        state = declare_blockers(state, {"fst1": ["fsb1"]})
        state = resolve_combat(state)

        # First strike phase: 4 power vs 2 toughness blocker -> 2 trample to player
        # Blocker dies in FS. Regular phase: attacker has first_strike only (not DS)
        # so it already dealt damage in FS — no regular damage.
        # Total: 2 trample damage from FS
        assert state.game.players[1].life == 18

    def test_no_trample_first_strike_kills_blocker_no_damage_to_player(self):
        """Non-trample: if first strike kills all blockers, NO damage to player."""
        from src.decks.duel_engine import declare_attackers, declare_blockers, resolve_combat

        attacker = _creature(
            name="FSOnly",
            instance_id="fso1",
            power="4",
            toughness="4",
            keywords={"first_strike"},
        )
        blocker = _creature(
            name="SmallBlocker",
            instance_id="nsb1",
            power="1",
            toughness="2",
        )
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            p1_life=20,
        )

        state = declare_attackers(state, ["fso1"])
        state = declare_blockers(state, {"fso1": ["nsb1"]})
        state = resolve_combat(state)

        # First strike kills blocker. No trample. Regular phase: blockers dead,
        # but no trample => no damage to player. Already dealt in FS but only to blocker.
        assert state.game.players[1].life == 20

    def test_double_strike_trample(self):
        """Double strike + trample: excess in both phases."""
        from src.decks.duel_engine import declare_attackers, declare_blockers, resolve_combat

        attacker = _creature(
            name="DSTramp",
            instance_id="dst1",
            power="5",
            toughness="5",
            keywords={"double_strike", "trample"},
        )
        blocker = _creature(
            name="ToughBlocker",
            instance_id="tb1",
            power="1",
            toughness="3",
        )
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            p1_life=20,
        )

        state = declare_attackers(state, ["dst1"])
        state = declare_blockers(state, {"dst1": ["tb1"]})
        state = resolve_combat(state)

        # First strike phase: 5 power vs 3 toughness blocker = 3 lethal + 2 trample
        # Blocker dies. Regular phase (double strike): all blockers dead, trample
        # => full 5 damage to player
        # Total: 2 + 5 = 7 trample
        assert state.game.players[1].life == 13


# ---------------------------------------------------------------------------
# 4. _has_summoning_sickness helper
# ---------------------------------------------------------------------------


class TestHasSummoningSicknessHelper:
    def test_helper_returns_true_for_new_creature(self):
        """Helper returns True for creature that entered this turn."""
        from src.decks.duel_engine import _has_summoning_sickness

        c = _creature(entered_turn=3)
        assert _has_summoning_sickness(c, 3) is True

    def test_helper_returns_false_for_haste(self):
        """Helper returns False for creature with haste."""
        from src.decks.duel_engine import _has_summoning_sickness

        c = _creature(entered_turn=3, keywords={"haste"})
        assert _has_summoning_sickness(c, 3) is False

    def test_helper_returns_false_for_old_creature(self):
        """Helper returns False for creature from a previous turn."""
        from src.decks.duel_engine import _has_summoning_sickness

        c = _creature(entered_turn=1)
        assert _has_summoning_sickness(c, 3) is False

    def test_helper_returns_false_for_entered_turn_zero(self):
        """Helper returns False when entered_turn=0 and current turn >= 1."""
        from src.decks.duel_engine import _has_summoning_sickness

        c = _creature(entered_turn=0)
        assert _has_summoning_sickness(c, 1) is False
