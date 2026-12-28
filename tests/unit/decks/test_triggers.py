"""Tests for trigger parser and resolver."""

from __future__ import annotations

from src.decks.triggers import (
    TriggerDef,
    TriggerEffect,
    TriggerEvent,
    parse_triggers,
    resolve_triggers,
)

# ---------------------------------------------------------------------------
# parse_triggers — ETB effects
# ---------------------------------------------------------------------------


class TestParseTriggerETB:
    def test_etb_draw_a_card(self):
        result = parse_triggers("When ~ enters the battlefield, draw a card")
        assert len(result) == 1
        assert result[0].event == TriggerEvent.ETB
        assert result[0].effect == TriggerEffect.DRAW
        assert result[0].value == 1

    def test_etb_draw_two_cards(self):
        result = parse_triggers("When Mulldrifter enters the battlefield, draw two cards")
        assert len(result) == 1
        assert result[0].event == TriggerEvent.ETB
        assert result[0].effect == TriggerEffect.DRAW
        assert result[0].value == 2

    def test_etb_deal_damage(self):
        result = parse_triggers("When ~ enters the battlefield, deals 3 damage to any target")
        assert len(result) == 1
        assert result[0].event == TriggerEvent.ETB
        assert result[0].effect == TriggerEffect.DEAL_DAMAGE
        assert result[0].value == 3

    def test_etb_destroy(self):
        result = parse_triggers("When ~ enters the battlefield, destroy target creature")
        assert len(result) == 1
        assert result[0].event == TriggerEvent.ETB
        assert result[0].effect == TriggerEffect.DESTROY


# ---------------------------------------------------------------------------
# parse_triggers — dies
# ---------------------------------------------------------------------------


class TestParseTriggerDies:
    def test_dies_draw(self):
        result = parse_triggers("When ~ dies, draw a card")
        assert len(result) == 1
        assert result[0].event == TriggerEvent.DIES
        assert result[0].effect == TriggerEffect.DRAW


# ---------------------------------------------------------------------------
# parse_triggers — attacks
# ---------------------------------------------------------------------------


class TestParseTriggerAttacks:
    def test_attacks_create_token(self):
        result = parse_triggers("Whenever ~ attacks, create a 1/1 white Soldier creature token")
        assert len(result) == 1
        assert result[0].event == TriggerEvent.ATTACKS
        assert result[0].effect == TriggerEffect.CREATE_TOKEN


# ---------------------------------------------------------------------------
# parse_triggers — deals damage
# ---------------------------------------------------------------------------


class TestParseTriggerDealsDamage:
    def test_deals_damage_draw(self):
        result = parse_triggers("Whenever ~ deals combat damage, draw a card")
        assert len(result) == 1
        assert result[0].event == TriggerEvent.DEALS_DAMAGE
        assert result[0].effect == TriggerEffect.DRAW


# ---------------------------------------------------------------------------
# parse_triggers — upkeep
# ---------------------------------------------------------------------------


class TestParseTriggerUpkeep:
    def test_upkeep_gain_life(self):
        result = parse_triggers("At the beginning of your upkeep, gain 3 life")
        assert len(result) == 1
        assert result[0].event == TriggerEvent.UPKEEP
        assert result[0].effect == TriggerEffect.GAIN_LIFE
        assert result[0].value == 3


# ---------------------------------------------------------------------------
# parse_triggers — edge cases
# ---------------------------------------------------------------------------


class TestParseTriggerEdgeCases:
    def test_no_trigger_text(self):
        result = parse_triggers("Flying, trample")
        assert result == []

    def test_none_input(self):
        result = parse_triggers(None)
        assert result == []

    def test_empty_string(self):
        result = parse_triggers("")
        assert result == []

    def test_plain_rules_text_no_trigger(self):
        result = parse_triggers("Creatures you control get +1/+1.")
        assert result == []


# ---------------------------------------------------------------------------
# resolve_triggers
# ---------------------------------------------------------------------------


class TestResolveTriggers:
    def _make_card_with_triggers(self, triggers: list[TriggerDef]):
        """Create a mock card-like object with triggers attribute."""

        class _Card:
            pass

        c = _Card()
        c.triggers = triggers
        return c

    def test_resolve_matching_event(self):
        trigger = TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.DRAW,
            value=2,
        )
        card = self._make_card_with_triggers([trigger])
        effects = resolve_triggers(TriggerEvent.ETB, card, None, 0)
        assert len(effects) == 1
        assert effects[0]["effect"] == "draw"
        assert effects[0]["value"] == 2

    def test_resolve_wrong_event_returns_empty(self):
        trigger = TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.DRAW,
            value=1,
        )
        card = self._make_card_with_triggers([trigger])
        effects = resolve_triggers(TriggerEvent.DIES, card, None, 0)
        assert effects == []

    def test_resolve_no_triggers_returns_empty(self):
        card = self._make_card_with_triggers([])
        effects = resolve_triggers(TriggerEvent.ETB, card, None, 0)
        assert effects == []

    def test_resolve_card_without_triggers_attr(self):
        """Card object missing triggers attribute entirely."""

        class _Bare:
            pass

        effects = resolve_triggers(TriggerEvent.ETB, _Bare(), None, 0)
        assert effects == []

    def test_resolve_multiple_triggers_same_event(self):
        t1 = TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.DRAW,
            value=1,
        )
        t2 = TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.GAIN_LIFE,
            value=3,
        )
        card = self._make_card_with_triggers([t1, t2])
        effects = resolve_triggers(TriggerEvent.ETB, card, None, 0)
        assert len(effects) == 2
        effect_types = {e["effect"] for e in effects}
        assert effect_types == {"draw", "gain_life"}
