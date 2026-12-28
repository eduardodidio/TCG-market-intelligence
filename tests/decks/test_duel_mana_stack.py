"""Integration tests for duel_engine with Stack + Mana + Permanents — F217."""

import random

from src.decks.duel_engine import (
    advance_turn,
    apply_aura_buffs,
    apply_equipment_buffs,
    cast_spell_on_stack,
    detach_on_leave,
    initialize_duel,
    pass_priority_action,
)
from src.decks.game_actions import (
    cast_spell,
    play_land,
    tap_for_mana,
)


def _simple_deck():
    """Deck with basic lands and cheap creatures."""
    return [
        {"name": "Plains", "type_line": "Basic Land - Plains", "quantity": 15},
        {
            "name": "Holy Cat",
            "type_line": "Creature - Cat",
            "mana_cost": "{W}",
            "power": "1",
            "toughness": "1",
            "oracle_text": "",
            "quantity": 10,
        },
        {
            "name": "Angel",
            "type_line": "Creature - Angel",
            "mana_cost": "{3}{W}{W}",
            "power": "4",
            "toughness": "4",
            "oracle_text": "Flying",
            "quantity": 5,
        },
    ]


def _deck_with_instants():
    """Deck with instants and counterspells."""
    return [
        {"name": "Island", "type_line": "Basic Land - Island", "quantity": 15},
        {
            "name": "Wind Drake",
            "type_line": "Creature - Drake",
            "mana_cost": "{2}{U}",
            "power": "2",
            "toughness": "2",
            "oracle_text": "Flying",
            "quantity": 5,
        },
        {
            "name": "Counterspell",
            "type_line": "Instant",
            "mana_cost": "{U}{U}",
            "oracle_text": "Counter target spell.",
            "quantity": 5,
        },
        {
            "name": "Opt",
            "type_line": "Instant",
            "mana_cost": "{U}",
            "oracle_text": "Scry 1, then draw a card.",
            "quantity": 5,
        },
    ]


def _deck_with_equipment():
    """Deck with equipment cards."""
    return [
        {"name": "Plains", "type_line": "Basic Land - Plains", "quantity": 15},
        {
            "name": "Soldier",
            "type_line": "Creature - Human Soldier",
            "mana_cost": "{W}",
            "power": "1",
            "toughness": "1",
            "oracle_text": "",
            "quantity": 10,
        },
        {
            "name": "Bonesplitter",
            "type_line": "Artifact - Equipment",
            "mana_cost": "{1}",
            "oracle_text": "Equipped creature gets +2/+0.\nEquip {1}",
            "quantity": 5,
        },
    ]


class TestBasicMana:
    def test_duel_with_mana_enabled(self):
        rng = random.Random(42)
        duel = initialize_duel(
            _simple_deck(), _simple_deck(), rng=rng, enable_stack=True, enable_mana=True
        )
        assert duel.mana_enabled is True
        assert duel.stack is not None
        assert duel.stack.is_empty()

    def test_tap_land_for_mana(self):
        rng = random.Random(42)
        duel = initialize_duel(_simple_deck(), _simple_deck(), rng=rng, enable_mana=True)
        game = duel.game
        p0 = game.players[0]
        # Play a land from hand
        land = next((c for c in p0.hand if c.is_land), None)
        if land:
            play_land(game, land.instance_id, 0)
            color = tap_for_mana(game, land.instance_id, 0)
            assert color == "W"
            assert p0.mana_pool["W"] == 1
            assert land.tapped is True

    def test_cannot_cast_without_mana(self):
        rng = random.Random(42)
        duel = initialize_duel(_simple_deck(), _simple_deck(), rng=rng, enable_mana=True)
        game = duel.game
        p0 = game.players[0]
        # Try to cast a spell without mana
        spell = next((c for c in p0.hand if not c.is_land), None)
        if spell:
            result = cast_spell(game, spell.instance_id, 0, validate_mana=True)
            assert result is False
            assert spell in p0.hand  # still in hand

    def test_cast_with_sufficient_mana(self):
        rng = random.Random(42)
        duel = initialize_duel(_simple_deck(), _simple_deck(), rng=rng, enable_mana=True)
        game = duel.game
        p0 = game.players[0]
        # Play a land, tap for mana, cast 1-mana creature
        land = next((c for c in p0.hand if c.is_land), None)
        spell = next((c for c in p0.hand if not c.is_land and c.cmc == 1), None)
        if land and spell:
            play_land(game, land.instance_id, 0)
            tap_for_mana(game, land.instance_id, 0)
            result = cast_spell(game, spell.instance_id, 0, validate_mana=True)
            assert result is True
            assert spell not in p0.hand

    def test_mana_pool_empties_on_turn(self):
        rng = random.Random(42)
        duel = initialize_duel(_simple_deck(), _simple_deck(), rng=rng, enable_mana=True)
        game = duel.game
        p0 = game.players[0]
        # Give P0 some mana
        p0.mana_pool["W"] = 3
        # Advance turn
        advance_turn(duel)
        # P0's mana should not be affected here (it's P1's turn now)
        # But on P1's turn, P1's pool should be empty
        p1 = game.players[1]
        assert p1.mana_pool["W"] == 0

    def test_dual_land_color_choice(self):
        rng = random.Random(42)
        deck = [
            {"name": "Tundra", "type_line": "Land - Plains Island", "quantity": 15},
            {
                "name": "Cat",
                "type_line": "Creature - Cat",
                "mana_cost": "{W}",
                "power": "1",
                "toughness": "1",
                "oracle_text": "",
                "quantity": 15,
            },
        ]
        duel = initialize_duel(deck, deck, rng=rng, enable_mana=True)
        game = duel.game
        p0 = game.players[0]
        land = next((c for c in p0.hand if c.is_land), None)
        if land:
            play_land(game, land.instance_id, 0)
            color = tap_for_mana(game, land.instance_id, 0, color_choice="U")
            assert color == "U"
            assert p0.mana_pool["U"] == 1
            assert p0.mana_pool["W"] == 0


class TestStack:
    def test_cast_on_stack(self):
        rng = random.Random(42)
        duel = initialize_duel(
            _simple_deck(), _simple_deck(), rng=rng, enable_stack=True, enable_mana=False
        )
        game = duel.game
        p0 = game.players[0]
        spell = next((c for c in p0.hand if not c.is_land), None)
        if spell:
            cast_spell_on_stack(duel, spell.instance_id, 0)
            assert duel.stack.size() == 1
            assert duel.stack.peek().card_name == spell.name

    def test_stack_resolves(self):
        rng = random.Random(42)
        duel = initialize_duel(_simple_deck(), _simple_deck(), rng=rng, enable_stack=True)
        game = duel.game
        p0 = game.players[0]
        spell = next((c for c in p0.hand if not c.is_land), None)
        if spell:
            spell_name = spell.name
            cast_spell_on_stack(duel, spell.instance_id, 0)
            # After cast, priority goes to opponent (player 1)
            # Player 1 passes priority
            pass_priority_action(duel, 1)
            # Player 0 (active) passes priority -> both passed -> resolves
            pass_priority_action(duel, 0)
            # Spell should be on battlefield (it's a creature)
            bf_names = [c.name for c in p0.battlefield]
            assert spell_name in bf_names

    def test_backward_compat_no_stack(self):
        rng = random.Random(42)
        duel = initialize_duel(_simple_deck(), _simple_deck(), rng=rng)
        assert duel.stack is None
        assert duel.mana_enabled is False
        # Cast works immediately
        game = duel.game
        p0 = game.players[0]
        spell = next((c for c in p0.hand if not c.is_land), None)
        if spell:
            result = cast_spell(game, spell.instance_id, 0)
            assert result is True

    def test_backward_compat_no_mana_validation(self):
        rng = random.Random(42)
        duel = initialize_duel(_simple_deck(), _simple_deck(), rng=rng)
        game = duel.game
        p0 = game.players[0]
        spell = next((c for c in p0.hand if not c.is_land), None)
        if spell:
            result = cast_spell(game, spell.instance_id, 0, validate_mana=False)
            assert result is True


class TestEquipmentAura:
    def test_equipment_buffs(self):
        rng = random.Random(42)
        duel = initialize_duel(_deck_with_equipment(), _simple_deck(), rng=rng)
        game = duel.game
        p0 = game.players[0]
        # Manually put a soldier and equipment on battlefield
        from src.decks.game_state import CardInstance

        soldier = CardInstance(
            name="Soldier",
            type_line="Creature - Human Soldier",
            power="1",
            toughness="1",
        )
        equip = CardInstance(
            name="Bonesplitter",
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
        p0.battlefield.append(soldier)
        p0.battlefield.append(equip)
        # Attach
        equip.attached_to = soldier.instance_id
        soldier.attached_equipment = [equip.instance_id]
        # Check buffs — returns dict[str, tuple[int, int, set[str]]]
        buffs = apply_equipment_buffs(p0.battlefield, 0)
        assert soldier.instance_id in buffs
        assert buffs[soldier.instance_id][0] == 2  # +2 power
        assert buffs[soldier.instance_id][1] == 0  # +0 toughness

    def test_aura_buffs(self):
        from src.decks.game_state import CardInstance

        rng = random.Random(42)
        duel = initialize_duel(_simple_deck(), _simple_deck(), rng=rng)
        p0 = duel.game.players[0]
        creature = CardInstance(
            name="Bear",
            type_line="Creature - Bear",
            power="2",
            toughness="2",
        )
        aura = CardInstance(
            name="Holy Strength",
            type_line="Enchantment - Aura",
            permanent_info={
                "is_aura": True,
                "is_equipment": False,
                "is_artifact_creature": False,
                "types": ["enchantment"],
                "subtypes": ["aura"],
            },
            card_data={"oracle_text": "Enchant creature\nEnchanted creature gets +1/+2"},
        )
        p0.battlefield.append(creature)
        p0.battlefield.append(aura)
        aura.attached_to = creature.instance_id
        creature.enchanted_by = [aura.instance_id]
        buffs = apply_aura_buffs(p0.battlefield, 0)
        assert creature.instance_id in buffs
        assert buffs[creature.instance_id][0] == 1  # +1 power
        assert buffs[creature.instance_id][1] == 2  # +2 toughness

    def test_detach_equipment_on_creature_death(self):
        from src.decks.game_state import CardInstance

        rng = random.Random(42)
        duel = initialize_duel(_simple_deck(), _simple_deck(), rng=rng)
        p0 = duel.game.players[0]
        creature = CardInstance(
            name="Soldier",
            type_line="Creature - Human Soldier",
            power="1",
            toughness="1",
        )
        equip = CardInstance(
            name="Bonesplitter",
            type_line="Artifact - Equipment",
            permanent_info={
                "is_equipment": True,
                "is_aura": False,
                "is_artifact_creature": False,
                "types": ["artifact"],
                "subtypes": ["equipment"],
            },
        )
        p0.battlefield.append(creature)
        p0.battlefield.append(equip)
        equip.attached_to = creature.instance_id
        creature.attached_equipment = [equip.instance_id]
        # Simulate creature leaving
        detach_on_leave(duel, creature.instance_id, 0)
        assert equip.attached_to is None
        # Equipment stays on battlefield
        assert equip in p0.battlefield
