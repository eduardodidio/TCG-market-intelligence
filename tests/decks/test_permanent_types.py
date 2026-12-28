"""Tests for src/decks/permanent_types.py — F217 Permanent Types."""

from src.decks.permanent_types import (
    PermanentSubtype,
    PermanentType,
    can_attach_to,
    classify_permanent,
    get_continuous_effect,
    get_enchant_target,
    get_equip_cost,
    get_equipment_bonus,
)


class TestClassifyPermanent:
    def test_creature(self):
        info = classify_permanent("Creature - Elf Warrior")
        assert PermanentType.CREATURE in info.types
        assert info.is_permanent

    def test_enchantment_aura(self):
        info = classify_permanent("Enchantment - Aura", "Enchant creature")
        assert PermanentType.ENCHANTMENT in info.types
        assert PermanentSubtype.AURA in info.subtypes
        assert info.is_aura is True
        assert info.enchant_target_type == "creature"

    def test_equipment(self):
        info = classify_permanent("Artifact - Equipment", "Equip {2}")
        assert PermanentType.ARTIFACT in info.types
        assert PermanentSubtype.EQUIPMENT in info.subtypes
        assert info.is_equipment is True
        assert info.equip_cost == "{2}"

    def test_artifact_creature(self):
        info = classify_permanent("Artifact Creature - Golem")
        assert PermanentType.ARTIFACT in info.types
        assert PermanentType.CREATURE in info.types
        assert info.is_artifact_creature is True

    def test_global_enchantment(self):
        info = classify_permanent("Enchantment")
        assert PermanentType.ENCHANTMENT in info.types
        assert PermanentSubtype.GLOBAL_ENCHANTMENT in info.subtypes

    def test_land(self):
        info = classify_permanent("Basic Land - Plains")
        assert PermanentType.LAND in info.types
        assert info.is_permanent

    def test_instant_not_permanent(self):
        info = classify_permanent("Instant")
        assert len(info.types) == 0
        assert info.is_permanent is False

    def test_sorcery_not_permanent(self):
        info = classify_permanent("Sorcery")
        assert len(info.types) == 0
        assert info.is_permanent is False

    def test_none_type_line(self):
        info = classify_permanent(None)
        assert len(info.types) == 0

    def test_planeswalker(self):
        info = classify_permanent("Planeswalker - Jace")
        assert PermanentType.PLANESWALKER in info.types

    def test_vehicle(self):
        info = classify_permanent("Artifact - Vehicle")
        assert PermanentSubtype.VEHICLE in info.subtypes

    def test_saga(self):
        info = classify_permanent("Enchantment - Saga")
        assert PermanentSubtype.SAGA in info.subtypes


class TestGetEnchantTarget:
    def test_enchant_creature(self):
        assert get_enchant_target("Enchant creature") == "creature"

    def test_enchant_land(self):
        assert get_enchant_target("Enchant land") == "land"

    def test_enchant_permanent(self):
        assert get_enchant_target("Enchant permanent") == "permanent"

    def test_no_enchant(self):
        assert get_enchant_target("Draw two cards.") is None

    def test_none(self):
        assert get_enchant_target(None) is None


class TestGetEquipCost:
    def test_basic_cost(self):
        assert get_equip_cost("Equip {2}") == "{2}"

    def test_colored_cost(self):
        assert get_equip_cost("Equip {1}{W}") == "{1}{W}"

    def test_no_equip(self):
        assert get_equip_cost("Flying") is None

    def test_none(self):
        assert get_equip_cost(None) is None


class TestCanAttachTo:
    def test_aura_to_creature(self):
        info = classify_permanent("Enchantment - Aura", "Enchant creature")
        assert can_attach_to(info, "Creature - Elf") is True

    def test_aura_to_land_mismatch(self):
        info = classify_permanent("Enchantment - Aura", "Enchant creature")
        assert can_attach_to(info, "Basic Land - Plains") is False

    def test_equipment_to_creature(self):
        info = classify_permanent("Artifact - Equipment", "Equip {2}")
        assert can_attach_to(info, "Creature - Human") is True

    def test_equipment_to_enchantment(self):
        info = classify_permanent("Artifact - Equipment", "Equip {2}")
        assert can_attach_to(info, "Enchantment") is False

    def test_enchant_permanent(self):
        info = classify_permanent("Enchantment - Aura", "Enchant permanent")
        assert can_attach_to(info, "Artifact") is True

    def test_no_target(self):
        info = classify_permanent("Enchantment - Aura", "Enchant creature")
        assert can_attach_to(info, None) is False


class TestGetContinuousEffect:
    def test_pump_all(self):
        result = get_continuous_effect("Creatures you control get +1/+1")
        assert result == {"type": "pump_all", "power": 1, "toughness": 1}

    def test_no_lifegain(self):
        result = get_continuous_effect("Your opponents can't gain life")
        assert result == {"type": "prevention", "effect": "no_lifegain"}

    def test_no_effect(self):
        assert get_continuous_effect("Draw a card.") is None

    def test_none(self):
        assert get_continuous_effect(None) is None


class TestGetEquipmentBonus:
    def test_power_toughness(self):
        result = get_equipment_bonus("Equipped creature gets +2/+1")
        assert result == {"power": 2, "toughness": 1, "keywords": []}

    def test_with_keyword(self):
        result = get_equipment_bonus("Equipped creature gets +1/+1 and has flying")
        assert result == {"power": 1, "toughness": 1, "keywords": ["flying"]}

    def test_no_bonus(self):
        assert get_equipment_bonus("Tap: Draw a card.") is None

    def test_none(self):
        assert get_equipment_bonus(None) is None
