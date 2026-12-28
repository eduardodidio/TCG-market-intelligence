"""Integration tests: multiple mechanics working together in realistic duel scenarios.

Tests cross-cutting scenarios that span triggers, counters, keywords, equipment,
auras, tokens, and state-based actions all interacting during actual gameplay.
"""

from __future__ import annotations

import pytest

from src.decks.duel_engine import (
    DuelState,
    _check_state_based_actions,
    _fire_triggers,
    add_counters,
    advance_turn,
    attach_aura,
    attach_equipment,
    create_token_on_battlefield,
    declare_attackers,
    declare_blockers,
    initialize_duel,
    resolve_combat,
)
from src.decks.game_state import CardInstance, GameState, Phase, PlayerState
from src.decks.static_abilities import parse_static_abilities
from src.decks.triggers import parse_triggers

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def _make_creature(
    name: str,
    power: int,
    toughness: int,
    keywords: set[str] | None = None,
    oracle_text: str | None = None,
    mana_cost: str = "{1}",
    **kwargs,
) -> CardInstance:
    """Create a CardInstance creature for testing."""
    ci = CardInstance(
        name=name,
        type_line="Creature - Test",
        power=str(power),
        toughness=str(toughness),
        cmc=1,
        mana_cost=mana_cost,
        keywords=keywords or set(),
        card_data={"oracle_text": oracle_text or ""},
    )
    ci.triggers = parse_triggers(oracle_text) if oracle_text else []
    ci.static_abilities = parse_static_abilities(oracle_text) if oracle_text else []
    for k, v in kwargs.items():
        setattr(ci, k, v)
    return ci


def _make_equipment(
    name: str,
    oracle_text: str,
) -> CardInstance:
    """Create an equipment artifact for testing."""
    from src.decks.permanent_types import classify_permanent

    ci = CardInstance(
        name=name,
        type_line="Artifact - Equipment",
        cmc=2,
        mana_cost="{2}",
        card_data={"oracle_text": oracle_text},
    )
    pinfo = classify_permanent(ci.type_line, oracle_text)
    ci.permanent_info = {
        "types": sorted(t.value for t in pinfo.types),
        "is_equipment": pinfo.is_equipment,
        "is_aura": pinfo.is_aura,
    }
    ci.equip_cost = pinfo.equip_cost
    return ci


def _make_aura(
    name: str,
    oracle_text: str,
) -> CardInstance:
    """Create an aura enchantment for testing."""
    from src.decks.permanent_types import classify_permanent

    ci = CardInstance(
        name=name,
        type_line="Enchantment - Aura",
        cmc=1,
        mana_cost="{W}",
        card_data={"oracle_text": oracle_text},
    )
    pinfo = classify_permanent(ci.type_line, oracle_text)
    ci.permanent_info = {
        "types": sorted(t.value for t in pinfo.types),
        "is_equipment": pinfo.is_equipment,
        "is_aura": pinfo.is_aura,
        "enchant_target_type": pinfo.enchant_target_type,
    }
    return ci


def _setup_duel(
    creatures_a: list[CardInstance] | None = None,
    creatures_b: list[CardInstance] | None = None,
    turn: int = 5,
    life: int = 40,
) -> DuelState:
    """Create a DuelState with given creatures on each side's battlefield.

    Sets turn high enough to avoid summoning sickness by default (entered_turn=0).
    Both players get 10 cards in library for draw triggers.
    """
    game = GameState(
        players=[PlayerState(life=life), PlayerState(life=life)],
        turn=turn,
        active_player=0,
        phase=Phase.MAIN1,
    )
    # Populate libraries for draw effects
    for pidx in range(2):
        for i in range(10):
            game.players[pidx].library.append(
                CardInstance(name=f"Library Card {pidx}-{i}", type_line="Creature - Filler")
            )

    if creatures_a:
        for c in creatures_a:
            game.players[0].battlefield.append(c)
    if creatures_b:
        for c in creatures_b:
            game.players[1].battlefield.append(c)

    return DuelState(game=game)


# ===========================================================================
# Scenario group 1: Full turn cycle with triggers
# ===========================================================================


class TestTriggerIntegration:
    """Test triggers firing during actual gameplay."""

    def test_etb_draw_trigger(self):
        """Cast a creature with 'When enters, draw a card' via ETB trigger."""
        sage = _make_creature(
            "Sage",
            2,
            2,
            oracle_text="When Sage enters the battlefield, draw a card.",
            mana_cost="{1}{U}",
        )
        duel = _setup_duel()
        player = duel.game.players[0]
        hand_before = len(player.hand)
        lib_before = len(player.library)

        # Place creature on battlefield and fire ETB
        player.battlefield.append(sage)
        _fire_triggers(duel, "etb", sage, 0)

        assert len(player.hand) == hand_before + 1, "ETB draw should add one card to hand"
        assert len(player.library) == lib_before - 1, "Library should shrink by one"

    def test_etb_token_trigger_creates_token(self):
        """Cast creature with 'When enters, create 1/1 token' -> 2 creatures total."""
        spawner = _make_creature(
            "Spawner",
            3,
            3,
            oracle_text="When Spawner enters the battlefield, create a 1/1 token.",
        )
        duel = _setup_duel()
        player = duel.game.players[0]

        player.battlefield.append(spawner)
        _fire_triggers(duel, "etb", spawner, 0)

        creatures_on_bf = [c for c in player.battlefield if "Creature" in (c.type_line or "")]
        assert len(creatures_on_bf) == 2, "Spawner + token = 2 creatures"
        tokens = [c for c in player.battlefield if c.is_token]
        assert len(tokens) == 1
        assert tokens[0].power == "1"
        assert tokens[0].toughness == "1"

    def test_dies_trigger_deals_damage(self):
        """Creature with 'When dies, deal 2 damage' dies in combat -> opponent loses 2 life."""
        bomber = _make_creature(
            "Bomber",
            1,
            1,
            oracle_text="When Bomber dies, it deals 2 damage to target player.",
        )
        blocker = _make_creature("Wall", 3, 3)

        duel = _setup_duel(creatures_a=[bomber], creatures_b=[blocker])
        opp_life_before = duel.game.players[1].life

        # Declare combat: bomber attacks, wall blocks
        declare_attackers(duel, [bomber.instance_id])
        declare_blockers(duel, {bomber.instance_id: [blocker.instance_id]})
        resolve_combat(duel)

        # Bomber dies (1/1 vs 3/3), dies trigger deals 2 damage
        assert bomber in duel.game.players[0].graveyard
        assert duel.game.players[1].life == opp_life_before - 2

    def test_upkeep_trigger_gains_life(self):
        """Creature with 'At upkeep, gain 1 life' fires after advance_turn."""
        healer = _make_creature(
            "Healer",
            1,
            1,
            oracle_text="At the beginning of your upkeep, gain 1 life.",
        )
        duel = _setup_duel(creatures_a=[healer])
        # advance_turn switches active player: player 1 becomes active,
        # then advance again to get back to player 0
        advance_turn(duel)  # now P1 active
        life_before = duel.game.players[0].life
        advance_turn(duel)  # now P0 active, upkeep fires for P0's permanents

        assert duel.game.players[0].life == life_before + 1

    def test_attack_trigger_pump(self):
        """Creature with 'Whenever attacks, put +1/+1 counter' gets counter on attack."""
        warrior = _make_creature(
            "Warrior",
            2,
            2,
            oracle_text="Whenever Warrior attacks, it gets +1/+1 until end of turn.",
        )
        # entered_turn must be before current turn to avoid summoning sickness
        warrior.entered_turn = 1

        duel = _setup_duel(creatures_a=[warrior])
        counters_before = warrior.counters.get("+1/+1", 0)

        declare_attackers(duel, [warrior.instance_id])

        counters_after = warrior.counters.get("+1/+1", 0)
        assert counters_after == counters_before + 1, "Attack trigger should add +1/+1 counter"

    def test_cascading_etb_token_to_etb(self):
        """ETB creates token, token's ETB fires too (but no infinite loop)."""
        # The token created has no triggers, so chain stops at depth 1
        spawner = _make_creature(
            "Chain Spawner",
            2,
            2,
            oracle_text="When Chain Spawner enters the battlefield, create a 1/1 token.",
        )
        duel = _setup_duel()
        player = duel.game.players[0]

        player.battlefield.append(spawner)
        _fire_triggers(duel, "etb", spawner, 0)

        tokens = [c for c in player.battlefield if c.is_token]
        assert len(tokens) == 1, "One token from spawner; token's ETB doesn't create more"


# ===========================================================================
# Scenario group 2: Combat with all keywords
# ===========================================================================


class TestCombatKeywords:
    """Full combat scenarios with multiple keywords."""

    def test_trample_through_blocker(self):
        """5/5 trample vs 2/2 blocker -> 3 damage to player."""
        trampler = _make_creature("Trampler", 5, 5, keywords={"trample"}, entered_turn=1)
        small = _make_creature("Small", 2, 2, entered_turn=1)

        duel = _setup_duel(creatures_a=[trampler], creatures_b=[small])
        opp_life = duel.game.players[1].life

        declare_attackers(duel, [trampler.instance_id])
        declare_blockers(duel, {trampler.instance_id: [small.instance_id]})
        resolve_combat(duel)

        assert duel.game.players[1].life == opp_life - 3, "3 trample damage should go through"
        assert small in duel.game.players[1].graveyard

    def test_defender_plus_reach_blocks_flyer(self):
        """0/4 defender with reach blocks 3/3 flying attacker."""
        flyer = _make_creature("Flyer", 3, 3, keywords={"flying"}, entered_turn=1)
        wall = _make_creature("Wall", 0, 4, keywords={"defender", "reach"}, entered_turn=1)

        duel = _setup_duel(creatures_a=[flyer], creatures_b=[wall])
        opp_life = duel.game.players[1].life

        declare_attackers(duel, [flyer.instance_id])
        declare_blockers(duel, {flyer.instance_id: [wall.instance_id]})
        resolve_combat(duel)

        # 3/3 vs 0/4: flyer doesn't die, wall survives (toughness 4 > power 3)
        assert duel.game.players[1].life == opp_life, "Blocked flyer deals no player damage"
        # Wall survives because 3 < 4
        assert wall in duel.game.players[1].battlefield

    def test_defender_cannot_attack(self):
        """Creature with defender cannot be declared as attacker."""
        wall = _make_creature("Wall", 0, 4, keywords={"defender"}, entered_turn=1)
        duel = _setup_duel(creatures_a=[wall])

        with pytest.raises(ValueError, match="defender"):
            declare_attackers(duel, [wall.instance_id])

    def test_haste_attacks_immediately(self):
        """Creature with haste can attack the turn it enters."""
        hasty = _make_creature("Hasty", 3, 1, keywords={"haste"})
        # entered_turn == current turn (5) but haste bypasses summoning sickness
        hasty.entered_turn = 5

        duel = _setup_duel(creatures_a=[hasty])
        opp_life = duel.game.players[1].life

        declare_attackers(duel, [hasty.instance_id])
        declare_blockers(duel, {})
        resolve_combat(duel)

        assert duel.game.players[1].life == opp_life - 3

    def test_summoning_sickness_then_next_turn(self):
        """Creature can't attack on entry turn, but can attack next turn."""
        soldier = _make_creature("Soldier", 2, 2)
        soldier.entered_turn = 5  # Same as current turn

        duel = _setup_duel(creatures_a=[soldier])

        # Can't attack this turn
        with pytest.raises(ValueError, match="summoning sickness"):
            declare_attackers(duel, [soldier.instance_id])

        # Advance two half-turns (opponent, then back to us)
        advance_turn(duel)
        advance_turn(duel)
        # Now on turn 7, soldier entered on 5 — no sickness

        duel.combat = None
        duel.game.phase = Phase.MAIN1
        declare_attackers(duel, [soldier.instance_id])
        declare_blockers(duel, {})
        resolve_combat(duel)

        assert duel.game.players[1].life < 40, "Soldier should have dealt damage"

    def test_deathtouch_trample_combo(self):
        """1/1 deathtouch trample vs 5/5 blocker -> 1 lethal damage to blocker, 0 trample."""
        assassin = _make_creature(
            "Assassin",
            1,
            1,
            keywords={"deathtouch", "trample"},
            entered_turn=1,
        )
        giant = _make_creature("Giant", 5, 5, entered_turn=1)

        duel = _setup_duel(creatures_a=[assassin], creatures_b=[giant])
        opp_life = duel.game.players[1].life

        declare_attackers(duel, [assassin.instance_id])
        declare_blockers(duel, {assassin.instance_id: [giant.instance_id]})
        resolve_combat(duel)

        # With deathtouch, only 1 damage is lethal. 1 power - 1 lethal = 0 trample.
        assert giant in duel.game.players[1].graveyard, "Giant should die to deathtouch"
        assert duel.game.players[1].life == opp_life, "No trample overflow (1 power, 1 assigned)"
        # Assassin also dies (took 5 damage from giant)
        assert assassin in duel.game.players[0].graveyard

    def test_flying_cannot_be_blocked_by_ground(self):
        """Flying creature cannot be blocked by creature without flying or reach."""
        flyer = _make_creature("Flyer", 2, 2, keywords={"flying"}, entered_turn=1)
        ground = _make_creature("Ground", 3, 3, entered_turn=1)

        duel = _setup_duel(creatures_a=[flyer], creatures_b=[ground])

        declare_attackers(duel, [flyer.instance_id])
        with pytest.raises(ValueError, match="cannot block flying"):
            declare_blockers(duel, {flyer.instance_id: [ground.instance_id]})


# ===========================================================================
# Scenario group 3: Counters + tokens in combat
# ===========================================================================


class TestCounterCombat:
    """Test counters affecting combat."""

    def test_plus_counter_increases_combat_damage(self):
        """2/2 with two +1/+1 counters (4/4) deals 4 damage unblocked."""
        soldier = _make_creature("Soldier", 2, 2, entered_turn=1)
        add_counters(soldier, "+1/+1", 2)

        duel = _setup_duel(creatures_a=[soldier])
        opp_life = duel.game.players[1].life

        declare_attackers(duel, [soldier.instance_id])
        declare_blockers(duel, {})
        resolve_combat(duel)

        assert duel.game.players[1].life == opp_life - 4

    def test_minus_counter_reduces_toughness_sba(self):
        """3/3 with 3 -1/-1 counters -> toughness 0 -> dies to SBA."""
        creature = _make_creature("Victim", 3, 3, entered_turn=1)
        duel = _setup_duel(creatures_a=[creature])

        add_counters(creature, "-1/-1", 3)
        _check_state_based_actions(duel)

        assert creature in duel.game.players[0].graveyard, "0 toughness creature should die to SBA"

    def test_pump_trigger_in_combat(self):
        """Creature with attack trigger pump: attacks as 2/2, counter makes it 3/3 for damage."""
        warrior = _make_creature(
            "Warrior",
            2,
            2,
            oracle_text="Whenever Warrior attacks, it gets +1/+1 until end of turn.",
            entered_turn=1,
        )
        duel = _setup_duel(creatures_a=[warrior])
        opp_life = duel.game.players[1].life

        declare_attackers(duel, [warrior.instance_id])
        # Attack trigger adds +1/+1 counter
        declare_blockers(duel, {})
        resolve_combat(duel)

        # Warrior now has a +1/+1 counter, so effective power is 3
        assert duel.game.players[1].life == opp_life - 3

    def test_token_creature_in_combat(self):
        """Token creature fights normally in combat."""
        duel = _setup_duel()
        token = create_token_on_battlefield(duel, 0, "Soldier Token", 2, 2)
        # Tokens have summoning sickness — set entered_turn to past
        token.entered_turn = 1

        blocker = _make_creature("Blocker", 1, 1, entered_turn=1)
        duel.game.players[1].battlefield.append(blocker)

        declare_attackers(duel, [token.instance_id])
        declare_blockers(duel, {token.instance_id: [blocker.instance_id]})
        resolve_combat(duel)

        # Token 2/2 kills 1/1 blocker
        assert blocker in duel.game.players[1].graveyard
        # Token survives (2 toughness > 1 power)
        assert any(c.instance_id == token.instance_id for c in duel.game.players[0].battlefield)

    def test_token_dies_removed_by_sba(self):
        """Token that dies goes to graveyard, then SBA cleans it up."""
        duel = _setup_duel()
        token = create_token_on_battlefield(duel, 0, "Weak Token", 1, 1)
        token.entered_turn = 1

        killer = _make_creature("Killer", 3, 3, entered_turn=1)
        duel.game.players[1].battlefield.append(killer)

        declare_attackers(duel, [token.instance_id])
        declare_blockers(duel, {token.instance_id: [killer.instance_id]})
        resolve_combat(duel)

        # Token should no longer be on the battlefield
        assert not any(
            c.name == "Weak Token" for c in duel.game.players[0].battlefield
        ), "Dead token should not be on battlefield"

        # Run SBA explicitly to clean token from graveyard
        _check_state_based_actions(duel)

        assert not any(
            c.name == "Weak Token" for c in duel.game.players[0].graveyard
        ), "Tokens should be cleaned from graveyard by SBA"


# ===========================================================================
# Scenario group 4: Equipment + aura in combat
# ===========================================================================


class TestEquipmentAura:
    """Equipment and aura interactions in combat."""

    def test_equipment_buff_in_combat(self):
        """Equip creature with +2/+0, verify combat damage includes bonus."""
        soldier = _make_creature("Soldier", 2, 2, entered_turn=1)
        sword = _make_equipment(
            "Sword",
            "Equipped creature gets +2/+0. Equip {2}",
        )

        duel = _setup_duel(creatures_a=[soldier])
        duel.game.players[0].battlefield.append(sword)
        attach_equipment(duel, sword.instance_id, soldier.instance_id, 0, pay_equip_cost=False)

        opp_life = duel.game.players[1].life
        declare_attackers(duel, [soldier.instance_id])
        declare_blockers(duel, {})
        resolve_combat(duel)

        # 2 base + 2 equipment = 4 damage
        assert duel.game.players[1].life == opp_life - 4

    def test_aura_buff_in_combat(self):
        """Aura enchanting creature boosts its stats in combat."""
        soldier = _make_creature("Soldier", 2, 2, entered_turn=1)
        aura = _make_aura(
            "Holy Strength",
            "Enchant creature\nEnchanted creature gets +1/+2.",
        )

        duel = _setup_duel(creatures_a=[soldier])
        duel.game.players[0].battlefield.append(aura)
        attach_aura(duel, aura.instance_id, soldier.instance_id, 0)

        opp_life = duel.game.players[1].life
        declare_attackers(duel, [soldier.instance_id])
        declare_blockers(duel, {})
        resolve_combat(duel)

        # 2 base + 1 aura = 3 damage
        assert duel.game.players[1].life == opp_life - 3

    def test_aura_fizzles_on_hexproof_opponent(self):
        """Cast aura on hexproof opponent creature -> aura goes to graveyard."""
        hexproof_creature = _make_creature("Invisible", 3, 3, keywords={"hexproof"}, entered_turn=1)
        aura = _make_aura(
            "Pacifism",
            "Enchant creature\nEnchanted creature gets +0/+0.",
        )

        duel = _setup_duel(creatures_b=[hexproof_creature])
        duel.game.players[0].battlefield.append(aura)

        result = attach_aura(duel, aura.instance_id, hexproof_creature.instance_id, 0)

        assert result is False, "Aura should fail on opponent's hexproof creature"
        assert aura in duel.game.players[0].graveyard, "Aura should go to graveyard"

    def test_equipment_survives_creature_death(self):
        """Equipped creature dies -> equipment stays on battlefield unattached."""
        soldier = _make_creature("Soldier", 1, 1, entered_turn=1)
        sword = _make_equipment(
            "Sword",
            "Equipped creature gets +1/+0. Equip {1}",
        )
        big_blocker = _make_creature("Big Blocker", 5, 5, entered_turn=1)

        duel = _setup_duel(creatures_a=[soldier], creatures_b=[big_blocker])
        duel.game.players[0].battlefield.append(sword)
        attach_equipment(duel, sword.instance_id, soldier.instance_id, 0, pay_equip_cost=False)

        declare_attackers(duel, [soldier.instance_id])
        declare_blockers(duel, {soldier.instance_id: [big_blocker.instance_id]})
        resolve_combat(duel)

        # Soldier dies
        assert soldier in duel.game.players[0].graveyard
        # Sword stays on battlefield, unattached
        assert any(c.instance_id == sword.instance_id for c in duel.game.players[0].battlefield)
        sword_on_bf = next(
            c for c in duel.game.players[0].battlefield if c.instance_id == sword.instance_id
        )
        assert sword_on_bf.attached_to is None, "Equipment should be unattached after creature dies"

    def test_aura_dies_with_creature(self):
        """Aura-enchanted creature dies -> aura goes to graveyard."""
        soldier = _make_creature("Soldier", 1, 1, entered_turn=1)
        aura = _make_aura(
            "Holy Strength",
            "Enchant creature\nEnchanted creature gets +1/+1.",
        )
        big_blocker = _make_creature("Big Blocker", 5, 5, entered_turn=1)

        duel = _setup_duel(creatures_a=[soldier], creatures_b=[big_blocker])
        duel.game.players[0].battlefield.append(aura)
        attach_aura(duel, aura.instance_id, soldier.instance_id, 0)

        declare_attackers(duel, [soldier.instance_id])
        declare_blockers(duel, {soldier.instance_id: [big_blocker.instance_id]})
        resolve_combat(duel)

        # Soldier dies (2/2 with aura vs 5/5)
        assert soldier in duel.game.players[0].graveyard
        # Aura should also be in graveyard
        assert aura in duel.game.players[0].graveyard

    def test_hexproof_allows_own_aura(self):
        """Hexproof prevents opponent aura but NOT own aura."""
        hexproof_creature = _make_creature("Guardian", 2, 2, keywords={"hexproof"}, entered_turn=1)
        aura = _make_aura(
            "Holy Strength",
            "Enchant creature\nEnchanted creature gets +1/+1.",
        )

        duel = _setup_duel(creatures_a=[hexproof_creature])
        duel.game.players[0].battlefield.append(aura)

        # Own aura on own hexproof creature should work
        result = attach_aura(duel, aura.instance_id, hexproof_creature.instance_id, 0)

        assert result is True, "Own aura on own hexproof creature should succeed"
        assert aura.attached_to == hexproof_creature.instance_id


# ===========================================================================
# Scenario group 5: Trigger cascades
# ===========================================================================


class TestTriggerCascades:
    """Trigger chain and depth scenarios."""

    def test_etb_token_no_infinite_loop(self):
        """ETB creates a token; token has no trigger so chain stops at depth 1."""
        spawner = _make_creature(
            "Spawner",
            2,
            2,
            oracle_text="When Spawner enters the battlefield, create a 1/1 token.",
        )
        duel = _setup_duel()
        player = duel.game.players[0]

        player.battlefield.append(spawner)
        _fire_triggers(duel, "etb", spawner, 0)

        tokens = [c for c in player.battlefield if c.is_token]
        assert len(tokens) == 1, "Only one token created; no infinite loop"

    def test_max_trigger_depth_stops_gracefully(self):
        """A self-referencing trigger chain respects MAX_TRIGGER_DEPTH."""
        import src.decks.duel_engine as de

        # We'll manually test that the depth guard works by temporarily
        # setting the global depth counter near the limit
        original_depth = de._trigger_depth

        # Create a card with a draw trigger
        card = _make_creature(
            "Deep Trigger",
            1,
            1,
            oracle_text="When Deep Trigger enters the battlefield, draw a card.",
        )
        duel = _setup_duel()
        duel.game.players[0].battlefield.append(card)

        # Set depth near max to test guard
        de._trigger_depth = 99
        try:
            # This should NOT raise — it should just return silently
            _fire_triggers(duel, "etb", card, 0)
        finally:
            de._trigger_depth = original_depth

    def test_multiple_dies_triggers_in_combat(self):
        """Multiple creatures die in combat -> all dies triggers fire."""
        bomber_a = _make_creature(
            "Bomber A",
            2,
            2,
            oracle_text="When Bomber A dies, it deals 1 damage to target player.",
            entered_turn=1,
        )
        bomber_b = _make_creature(
            "Bomber B",
            2,
            2,
            oracle_text="When Bomber B dies, it deals 1 damage to target player.",
            entered_turn=1,
        )
        # Both attack, both blocked by bigger creatures
        blocker_a = _make_creature("Guard A", 3, 3, entered_turn=1)
        blocker_b = _make_creature("Guard B", 3, 3, entered_turn=1)

        duel = _setup_duel(
            creatures_a=[bomber_a, bomber_b],
            creatures_b=[blocker_a, blocker_b],
        )
        opp_life = duel.game.players[1].life

        declare_attackers(duel, [bomber_a.instance_id, bomber_b.instance_id])
        declare_blockers(
            duel,
            {
                bomber_a.instance_id: [blocker_a.instance_id],
                bomber_b.instance_id: [blocker_b.instance_id],
            },
        )
        resolve_combat(duel)

        # Both bombers die, each deals 1 damage via dies trigger
        assert bomber_a in duel.game.players[0].graveyard
        assert bomber_b in duel.game.players[0].graveyard
        assert duel.game.players[1].life == opp_life - 2, "Both dies triggers should fire"


# ===========================================================================
# Scenario group 6: Backward compatibility
# ===========================================================================


class TestBackwardCompat:
    """Existing games still work with new mechanics wired in."""

    def test_duel_without_stack_or_mana(self):
        """Standard duel (defaults) completes without errors."""
        deck = [
            {
                "name": "Bear",
                "type_line": "Creature - Bear",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{1}{G}",
                "quantity": 20,
            },
            {"name": "Forest", "type_line": "Basic Land - Forest", "quantity": 20},
        ]
        duel = initialize_duel(deck, list(deck), life=20)
        assert duel is not None
        assert len(duel.game.players) == 2
        assert duel.game.players[0].life == 20
        assert duel.game.players[1].life == 20
        assert duel.stack is None
        assert duel.mana_enabled is False

    def test_ai_vs_ai_arena_runs(self):
        """Full AI vs AI game with all mechanics enabled completes without crash."""
        from src.decks.arena import run_ai_duel

        deck = [
            {
                "name": "Bear",
                "type_line": "Creature - Bear",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{1}{G}",
                "quantity": 15,
            },
            {"name": "Forest", "type_line": "Basic Land - Forest", "quantity": 15},
        ]
        import random

        result = run_ai_duel(
            deck, list(deck), max_turns=10, difficulty="basic", rng=random.Random(42)
        )
        assert result is not None
        assert result.turns >= 1

    def test_advance_turn_no_crash_with_no_creatures(self):
        """advance_turn works fine with empty battlefields."""
        duel = _setup_duel()
        # No creatures, just advance turn
        advance_turn(duel)
        assert duel.game.turn == 6
        advance_turn(duel)
        assert duel.game.turn == 7
