"""Tests for src/decks/stack.py — F217 Stack + Priority."""

from src.decks.stack import (
    GameStack,
    StackItem,
    StackItemType,
    create_ability_item,
    create_spell_item,
    is_counterspell,
    is_instant_speed,
)


class TestGameStack:
    def test_push_pop_lifo(self):
        stack = GameStack()
        item_a = StackItem(
            item_id="a",
            item_type=StackItemType.SPELL,
            card_instance_id="c1",
            card_name="A",
            controller=0,
        )
        item_b = StackItem(
            item_id="b",
            item_type=StackItemType.SPELL,
            card_instance_id="c2",
            card_name="B",
            controller=1,
        )
        stack.push(item_a)
        stack.push(item_b)
        assert stack.pop().card_name == "B"
        assert stack.pop().card_name == "A"

    def test_peek(self):
        stack = GameStack()
        item = StackItem(
            item_id="x",
            item_type=StackItemType.SPELL,
            card_instance_id="c1",
            card_name="X",
            controller=0,
        )
        stack.push(item)
        assert stack.peek().card_name == "X"
        assert stack.size() == 1  # not removed

    def test_is_empty(self):
        stack = GameStack()
        assert stack.is_empty() is True
        stack.push(
            StackItem(
                item_id="x",
                item_type=StackItemType.SPELL,
                card_instance_id="c1",
                card_name="X",
                controller=0,
            )
        )
        assert stack.is_empty() is False

    def test_size(self):
        stack = GameStack()
        assert stack.size() == 0
        stack.push(
            StackItem(
                item_id="a",
                item_type=StackItemType.SPELL,
                card_instance_id="c1",
                card_name="A",
                controller=0,
            )
        )
        stack.push(
            StackItem(
                item_id="b",
                item_type=StackItemType.SPELL,
                card_instance_id="c2",
                card_name="B",
                controller=0,
            )
        )
        assert stack.size() == 2

    def test_pop_empty(self):
        stack = GameStack()
        assert stack.pop() is None


class TestPassPriority:
    def test_two_player_both_pass(self):
        stack = GameStack()
        stack.push(
            StackItem(
                item_id="x",
                item_type=StackItemType.SPELL,
                card_instance_id="c1",
                card_name="X",
                controller=0,
            )
        )
        assert stack.pass_priority(0, num_players=2) is False
        assert stack.pass_priority(1, num_players=2) is True
        assert stack.all_passed is True

    def test_one_pass_not_all(self):
        stack = GameStack()
        stack.push(
            StackItem(
                item_id="x",
                item_type=StackItemType.SPELL,
                card_instance_id="c1",
                card_name="X",
                controller=0,
            )
        )
        assert stack.pass_priority(0, num_players=2) is False
        assert stack.all_passed is False

    def test_push_resets_pass(self):
        stack = GameStack()
        stack.push(
            StackItem(
                item_id="a",
                item_type=StackItemType.SPELL,
                card_instance_id="c1",
                card_name="A",
                controller=0,
            )
        )
        stack.pass_priority(0, num_players=2)
        # Push resets pass tracking
        stack.push(
            StackItem(
                item_id="b",
                item_type=StackItemType.SPELL,
                card_instance_id="c2",
                card_name="B",
                controller=1,
            )
        )
        assert stack._pass_count == 0

    def test_reset_priority(self):
        stack = GameStack()
        stack.reset_priority(1)
        assert stack.priority_player == 1
        assert stack._pass_count == 0

    def test_to_dict(self):
        stack = GameStack()
        stack.push(
            StackItem(
                item_id="a",
                item_type=StackItemType.SPELL,
                card_instance_id="c1",
                card_name="A",
                controller=0,
            )
        )
        d = stack.to_dict()
        assert d["size"] == 1
        assert len(d["items"]) == 1


class TestIsInstantSpeed:
    def test_instant_type(self):
        assert is_instant_speed("Instant", None) is True

    def test_flash_keyword(self):
        assert is_instant_speed("Creature - Elf", "Flash\nFlying") is True

    def test_sorcery(self):
        assert is_instant_speed("Sorcery", None) is False

    def test_creature_no_flash(self):
        assert is_instant_speed("Creature - Bear", None) is False

    def test_none(self):
        assert is_instant_speed(None, None) is False


class TestIsCounterspell:
    def test_counter_target_spell(self):
        assert is_counterspell("Counter target spell.") is True

    def test_counter_activated_ability(self):
        assert is_counterspell("Counter target activated ability.") is True

    def test_normal_spell(self):
        assert is_counterspell("Draw two cards.") is False

    def test_none(self):
        assert is_counterspell(None) is False


class TestCreateItems:
    def test_spell_item(self):
        card = {
            "instance_id": "abc",
            "name": "Lightning Bolt",
            "type_line": "Instant",
            "oracle_text": "Deal 3 damage.",
            "mana_cost": "{R}",
        }
        item = create_spell_item(card, controller=0)
        assert item.item_type == StackItemType.SPELL
        assert item.card_name == "Lightning Bolt"
        assert item.controller == 0
        assert item.is_instant is True

    def test_ability_item(self):
        card = {"instance_id": "xyz", "name": "Staff"}
        item = create_ability_item(
            card, controller=1, ability_text="Tap: draw a card", targets=["t1"]
        )
        assert item.item_type == StackItemType.ABILITY
        assert item.controller == 1
        assert item.targets == ["t1"]
        assert item.details == "Tap: draw a card"
