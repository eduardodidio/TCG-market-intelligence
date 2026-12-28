"""Tests for hexproof / shroud targeting validation.

F218-T06: Hexproof prevents opponents from targeting, shroud prevents
all targeting, ward logs a warning (V1).
"""

from __future__ import annotations

import uuid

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


def _aura(
    name: str = "Pacifism",
    instance_id: str | None = None,
) -> CardInstance:
    """Create a minimal aura CardInstance."""
    return CardInstance(
        instance_id=instance_id or str(uuid.uuid4())[:8],
        name=name,
        type_line="Enchantment - Aura",
        permanent_info={
            "is_aura": True,
            "is_equipment": False,
            "is_artifact_creature": False,
            "types": ["enchantment"],
            "subtypes": ["aura"],
        },
        card_data={"oracle_text": "Enchant creature"},
    )


def _equipment(
    name: str = "Bonesplitter",
    instance_id: str | None = None,
) -> CardInstance:
    """Create a minimal equipment CardInstance."""
    return CardInstance(
        instance_id=instance_id or str(uuid.uuid4())[:8],
        name=name,
        type_line="Artifact - Equipment",
        permanent_info={
            "is_equipment": True,
            "is_aura": False,
            "is_artifact_creature": False,
            "types": ["artifact"],
            "subtypes": ["equipment"],
        },
        card_data={"oracle_text": "Equipped creature gets +2/+0.\nEquip {1}"},
    )


# ---------------------------------------------------------------------------
# 1. _validate_target tests
# ---------------------------------------------------------------------------


class TestValidateTarget:
    def test_can_target_normal_creature(self):
        """Normal creature can be targeted by anyone."""
        from src.decks.duel_engine import _validate_target

        c = _creature(instance_id="bear1")
        state = _make_duel_state(p1_battlefield=[c])

        # Opponent (p0) targets p1's creature
        assert _validate_target(state, "bear1", 0, 1) is True
        # Controller (p1) targets own creature
        assert _validate_target(state, "bear1", 1, 1) is True

    def test_hexproof_blocks_opponent_targeting(self):
        """Hexproof creature cannot be targeted by opponent."""
        from src.decks.duel_engine import _validate_target

        c = _creature(instance_id="hex1", keywords={"hexproof"})
        state = _make_duel_state(p1_battlefield=[c])

        assert _validate_target(state, "hex1", 0, 1) is False

    def test_hexproof_allows_own_targeting(self):
        """Hexproof creature CAN be targeted by its controller."""
        from src.decks.duel_engine import _validate_target

        c = _creature(instance_id="hex1", keywords={"hexproof"})
        state = _make_duel_state(p1_battlefield=[c])

        assert _validate_target(state, "hex1", 1, 1) is True

    def test_shroud_blocks_all_targeting(self):
        """Shroud creature cannot be targeted by anyone, even controller."""
        from src.decks.duel_engine import _validate_target

        c = _creature(instance_id="shr1", keywords={"shroud"})
        state = _make_duel_state(p0_battlefield=[c])

        # Controller cannot target
        assert _validate_target(state, "shr1", 0, 0) is False
        # Opponent cannot target
        assert _validate_target(state, "shr1", 1, 0) is False

    def test_validate_target_nonexistent(self):
        """Nonexistent target returns False."""
        from src.decks.duel_engine import _validate_target

        state = _make_duel_state()
        assert _validate_target(state, "doesnt_exist", 0, 0) is False

    def test_validate_target_searches_all_players(self):
        """When target_player_idx is None, searches all battlefields."""
        from src.decks.duel_engine import _validate_target

        c = _creature(instance_id="hex2", keywords={"hexproof"})
        state = _make_duel_state(p1_battlefield=[c])

        # Opponent targeting without specifying player — should find and block
        assert _validate_target(state, "hex2", 0) is False
        # Controller targeting without specifying player — should allow
        assert _validate_target(state, "hex2", 1) is True

    def test_ward_logs_warning_but_allows(self):
        """Ward creature can be targeted (V1: warning only, no cost enforcement)."""
        from src.decks.duel_engine import _validate_target

        c = _creature(instance_id="ward1", keywords={"ward"})
        state = _make_duel_state(p1_battlefield=[c])

        # Opponent can still target (V1: cost not enforced)
        assert _validate_target(state, "ward1", 0, 1) is True


# ---------------------------------------------------------------------------
# 2. attach_aura + hexproof/shroud
# ---------------------------------------------------------------------------


class TestAuraHexproof:
    def test_aura_fizzles_on_hexproof(self):
        """Aura targeting opponent's hexproof creature fizzles."""
        from src.decks.duel_engine import attach_aura

        hexproof_creature = _creature(instance_id="hex1", keywords={"hexproof"})
        aura = _aura(instance_id="aura1")
        state = _make_duel_state(
            p0_battlefield=[aura],
            p1_battlefield=[hexproof_creature],
        )

        result = attach_aura(state, "aura1", "hex1", player_idx=0)

        assert result is False
        # Aura should be in graveyard (fizzled)
        assert any(c.instance_id == "aura1" for c in state.game.players[0].graveyard)
        # Aura should NOT be on battlefield
        assert not any(c.instance_id == "aura1" for c in state.game.players[0].battlefield)

    def test_aura_fizzles_on_shroud(self):
        """Aura targeting shroud creature fizzles (even own creature)."""
        from src.decks.duel_engine import attach_aura

        shroud_creature = _creature(instance_id="shr1", keywords={"shroud"})
        aura = _aura(instance_id="aura1")
        # Aura on p0, creature also on p0 (own creature with shroud)
        state = _make_duel_state(
            p0_battlefield=[aura, shroud_creature],
        )

        result = attach_aura(state, "aura1", "shr1", player_idx=0)

        assert result is False
        assert any(c.instance_id == "aura1" for c in state.game.players[0].graveyard)

    def test_aura_works_on_own_hexproof(self):
        """Controller CAN enchant own hexproof creature."""
        from src.decks.duel_engine import attach_aura

        hexproof_creature = _creature(instance_id="hex1", keywords={"hexproof"})
        aura = _aura(instance_id="aura1")
        state = _make_duel_state(
            p0_battlefield=[aura, hexproof_creature],
        )

        result = attach_aura(state, "aura1", "hex1", player_idx=0)

        assert result is True
        assert hexproof_creature.enchanted_by == ["aura1"]

    def test_aura_works_on_normal_opponent_creature(self):
        """Aura can target normal opponent creature."""
        from src.decks.duel_engine import attach_aura

        creature = _creature(instance_id="bear1")
        aura = _aura(instance_id="aura1")
        state = _make_duel_state(
            p0_battlefield=[aura],
            p1_battlefield=[creature],
        )

        result = attach_aura(state, "aura1", "bear1", player_idx=0)

        assert result is True


# ---------------------------------------------------------------------------
# 3. attach_equipment + shroud
# ---------------------------------------------------------------------------


class TestEquipmentHexproof:
    def test_equipment_works_on_own_hexproof(self):
        """Equipment can be attached to own hexproof creature."""
        from src.decks.duel_engine import attach_equipment

        hexproof_creature = _creature(instance_id="hex1", keywords={"hexproof"})
        equip = _equipment(instance_id="eq1")
        state = _make_duel_state(
            p0_battlefield=[hexproof_creature, equip],
        )
        state.mana_enabled = False

        result = attach_equipment(state, "eq1", "hex1", player_idx=0, pay_equip_cost=False)

        assert result is True
        assert "eq1" in hexproof_creature.attached_equipment

    def test_equipment_blocked_by_shroud(self):
        """Equipment cannot be attached to own shroud creature."""
        from src.decks.duel_engine import attach_equipment

        shroud_creature = _creature(instance_id="shr1", keywords={"shroud"})
        equip = _equipment(instance_id="eq1")
        state = _make_duel_state(
            p0_battlefield=[shroud_creature, equip],
        )
        state.mana_enabled = False

        result = attach_equipment(state, "eq1", "shr1", player_idx=0, pay_equip_cost=False)

        assert result is False


# ---------------------------------------------------------------------------
# 4. Trigger DESTROY + hexproof
# ---------------------------------------------------------------------------


class TestDestroyTriggerHexproof:
    def test_destroy_trigger_skips_hexproof(self):
        """DESTROY trigger skips hexproof creature, targets non-hexproof one."""
        from src.decks.duel_engine import _apply_trigger_effects

        hexproof_creature = _creature(
            name="Hexproof Angel",
            instance_id="hex1",
            power="5",
            toughness="5",
            keywords={"hexproof"},
        )
        normal_creature = _creature(
            name="Goblin",
            instance_id="gob1",
            power="1",
            toughness="1",
        )
        source = _creature(name="Source", instance_id="src1")
        state = _make_duel_state(
            p0_battlefield=[source],
            p1_battlefield=[hexproof_creature, normal_creature],
        )

        effects = [{"effect": "destroy", "value": 1}]
        _apply_trigger_effects(state, effects, source, player_idx=0)

        # Goblin should be destroyed, hexproof angel untouched
        p1_names = [c.name for c in state.game.players[1].battlefield]
        assert "Hexproof Angel" in p1_names
        assert "Goblin" not in p1_names

    def test_destroy_trigger_fizzles_all_hexproof(self):
        """DESTROY trigger does nothing when ALL opponent creatures have hexproof."""
        from src.decks.duel_engine import _apply_trigger_effects

        hex1 = _creature(name="Angel", instance_id="hex1", keywords={"hexproof"})
        hex2 = _creature(name="Sphinx", instance_id="hex2", keywords={"hexproof"})
        source = _creature(name="Source", instance_id="src1")
        state = _make_duel_state(
            p0_battlefield=[source],
            p1_battlefield=[hex1, hex2],
        )

        effects = [{"effect": "destroy", "value": 1}]
        _apply_trigger_effects(state, effects, source, player_idx=0)

        # Both creatures should still be on the battlefield
        assert len(state.game.players[1].battlefield) == 2

    def test_destroy_trigger_skips_shroud(self):
        """DESTROY trigger also skips shroud creatures."""
        from src.decks.duel_engine import _apply_trigger_effects

        shroud_creature = _creature(
            name="Shroud Beast",
            instance_id="shr1",
            power="4",
            toughness="4",
            keywords={"shroud"},
        )
        normal_creature = _creature(
            name="Soldier",
            instance_id="sol1",
            power="2",
            toughness="2",
        )
        source = _creature(name="Source", instance_id="src1")
        state = _make_duel_state(
            p0_battlefield=[source],
            p1_battlefield=[shroud_creature, normal_creature],
        )

        effects = [{"effect": "destroy", "value": 1}]
        _apply_trigger_effects(state, effects, source, player_idx=0)

        p1_names = [c.name for c in state.game.players[1].battlefield]
        assert "Shroud Beast" in p1_names
        assert "Soldier" not in p1_names


# ---------------------------------------------------------------------------
# 5. Combat — hexproof does NOT prevent combat damage or blocking
# ---------------------------------------------------------------------------


class TestHexproofCombat:
    def test_hexproof_does_not_prevent_combat_damage(self):
        """Hexproof creature still takes combat damage (targeting != damage)."""
        from src.decks.duel_engine import (
            declare_attackers,
            declare_blockers,
            resolve_combat,
        )

        attacker = _creature(name="Attacker", instance_id="atk1", power="3", toughness="3")
        blocker = _creature(
            name="Hexproof Blocker",
            instance_id="hex1",
            power="2",
            toughness="2",
            keywords={"hexproof"},
        )
        state = _make_duel_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
            turn=2,
            active_player=0,
        )

        declare_attackers(state, ["atk1"])
        declare_blockers(state, {"atk1": ["hex1"]})
        resolve_combat(state)

        # Hexproof blocker should take damage (2/2 blocked by 3/3 — should die)
        p1_names = [c.name for c in state.game.players[1].battlefield]
        assert "Hexproof Blocker" not in p1_names

    def test_hexproof_creature_can_be_blocked(self):
        """Hexproof creature can be blocked normally (blocking != targeting)."""
        from src.decks.duel_engine import (
            declare_attackers,
            declare_blockers,
            resolve_combat,
        )

        hexproof_attacker = _creature(
            name="Hexproof Attacker",
            instance_id="hex1",
            power="2",
            toughness="2",
            keywords={"hexproof"},
        )
        blocker = _creature(name="Wall", instance_id="wall1", power="0", toughness="4")
        state = _make_duel_state(
            p0_battlefield=[hexproof_attacker],
            p1_battlefield=[blocker],
            turn=2,
            active_player=0,
        )

        declare_attackers(state, ["hex1"])
        declare_blockers(state, {"hex1": ["wall1"]})
        resolve_combat(state)

        # Wall should survive (0/4 vs 2/2 — takes 2 damage, 4-2=2 > 0)
        p1_names = [c.name for c in state.game.players[1].battlefield]
        assert "Wall" in p1_names
        # Hexproof attacker takes 0 damage from wall, should survive
        p0_names = [c.name for c in state.game.players[0].battlefield]
        assert "Hexproof Attacker" in p0_names
