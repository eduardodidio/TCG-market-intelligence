"""Tests for normalize_event() alias resolution and MAX_TRIGGER_DEPTH constant."""

from __future__ import annotations

from src.decks.triggers import MAX_TRIGGER_DEPTH, TriggerEvent, normalize_event


class TestNormalizeEvent:
    """normalize_event maps string aliases to TriggerEvent members."""

    def test_etb_canonical(self) -> None:
        assert normalize_event("etb") is TriggerEvent.ETB

    def test_etb_full_name(self) -> None:
        assert normalize_event("enters_the_battlefield") is TriggerEvent.ETB

    def test_etb_enter_alias(self) -> None:
        assert normalize_event("enter") is TriggerEvent.ETB

    def test_dies(self) -> None:
        assert normalize_event("dies") is TriggerEvent.DIES

    def test_dies_death_alias(self) -> None:
        assert normalize_event("death") is TriggerEvent.DIES

    def test_dies_destroyed_alias(self) -> None:
        assert normalize_event("destroyed") is TriggerEvent.DIES

    def test_attacks(self) -> None:
        assert normalize_event("attacks") is TriggerEvent.ATTACKS

    def test_attacks_attack_alias(self) -> None:
        assert normalize_event("attack") is TriggerEvent.ATTACKS

    def test_attacks_attacking_alias(self) -> None:
        assert normalize_event("attacking") is TriggerEvent.ATTACKS

    def test_deals_damage(self) -> None:
        assert normalize_event("deals_damage") is TriggerEvent.DEALS_DAMAGE

    def test_deals_damage_short_alias(self) -> None:
        assert normalize_event("damage") is TriggerEvent.DEALS_DAMAGE

    def test_upkeep(self) -> None:
        assert normalize_event("upkeep") is TriggerEvent.UPKEEP

    def test_upkeep_begin_alias(self) -> None:
        assert normalize_event("begin_upkeep") is TriggerEvent.UPKEEP

    def test_unknown_returns_none(self) -> None:
        assert normalize_event("unknown_event") is None

    def test_case_insensitive(self) -> None:
        assert normalize_event("ETB") is TriggerEvent.ETB
        assert normalize_event("Enters_The_Battlefield") is TriggerEvent.ETB
        assert normalize_event("DIES") is TriggerEvent.DIES
        assert normalize_event("ATTACKS") is TriggerEvent.ATTACKS

    def test_empty_string_returns_none(self) -> None:
        assert normalize_event("") is None


class TestMaxTriggerDepth:
    """MAX_TRIGGER_DEPTH is a sensible constant."""

    def test_value(self) -> None:
        assert MAX_TRIGGER_DEPTH == 100

    def test_is_int(self) -> None:
        assert isinstance(MAX_TRIGGER_DEPTH, int)
