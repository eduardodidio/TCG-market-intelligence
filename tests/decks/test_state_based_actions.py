"""Tests for state-based actions, trigger loop guard, and trigger wiring in duel_engine.

F218-T03: SBA checker, normalize_event in _fire_triggers, upkeep triggers,
entered_turn on resolve, and loop guard.
"""

from __future__ import annotations

from src.decks.game_state import CardInstance, GameState, Phase, PlayerState
from src.decks.triggers import TriggerDef, TriggerEffect, TriggerEvent

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_duel_state(
    p0_battlefield: list[CardInstance] | None = None,
    p1_battlefield: list[CardInstance] | None = None,
    p0_life: int = 20,
    p1_life: int = 20,
    turn: int = 1,
):
    """Create a minimal DuelState for testing."""
    from src.decks.duel_engine import DuelState

    game = GameState(
        players=[
            PlayerState(life=p0_life, battlefield=p0_battlefield or []),
            PlayerState(life=p1_life, battlefield=p1_battlefield or []),
        ],
        turn=turn,
        active_player=0,
        phase=Phase.MAIN1,
    )
    return DuelState(game=game)


def _creature(
    name: str = "Bear",
    power: str = "2",
    toughness: str = "2",
    instance_id: str | None = None,
    is_token: bool = False,
    triggers: list | None = None,
    counters: dict | None = None,
) -> CardInstance:
    """Create a minimal creature CardInstance."""
    import uuid

    return CardInstance(
        instance_id=instance_id or str(uuid.uuid4())[:8],
        name=name,
        type_line="Creature",
        power=power,
        toughness=toughness,
        is_token=is_token,
        triggers=triggers or [],
        counters=counters or {},
    )


# ---------------------------------------------------------------------------
# SBA: toughness checks
# ---------------------------------------------------------------------------


class TestSBADestroy:
    def test_sba_destroys_zero_toughness(self):
        """Creature with 0 toughness is destroyed by SBA."""
        from src.decks.duel_engine import _check_state_based_actions

        c = _creature(name="Weakling", toughness="0")
        state = _make_duel_state(p0_battlefield=[c])

        actions = _check_state_based_actions(state)

        assert len(state.game.players[0].battlefield) == 0
        assert any(a["action"] == "sba_destroy" and a["card"] == "Weakling" for a in actions)

    def test_sba_destroys_negative_toughness(self):
        """Creature with negative toughness from -1/-1 counter is destroyed."""
        from src.decks.duel_engine import _check_state_based_actions

        c = _creature(name="Cursed", toughness="1", counters={"-1/-1": 2})
        state = _make_duel_state(p0_battlefield=[c])

        actions = _check_state_based_actions(state)

        assert len(state.game.players[0].battlefield) == 0
        assert any(a["action"] == "sba_destroy" for a in actions)

    def test_sba_ignores_positive_toughness(self):
        """SBA does not destroy creature with toughness > 0."""
        from src.decks.duel_engine import _check_state_based_actions

        c = _creature(name="Healthy", toughness="3")
        state = _make_duel_state(p0_battlefield=[c])

        actions = _check_state_based_actions(state)

        assert len(state.game.players[0].battlefield) == 1
        assert len(actions) == 0

    def test_sba_multiple_casualties(self):
        """Multiple creatures with toughness <= 0 are all destroyed."""
        from src.decks.duel_engine import _check_state_based_actions

        c1 = _creature(name="Weak1", toughness="0")
        c2 = _creature(name="Weak2", toughness="0")
        c3 = _creature(name="Strong", toughness="3")
        state = _make_duel_state(p0_battlefield=[c1, c2, c3])

        actions = _check_state_based_actions(state)

        assert len(state.game.players[0].battlefield) == 1
        assert state.game.players[0].battlefield[0].name == "Strong"
        destroy_actions = [a for a in actions if a["action"] == "sba_destroy"]
        assert len(destroy_actions) == 2


# ---------------------------------------------------------------------------
# SBA: token cleanup
# ---------------------------------------------------------------------------


class TestSBATokenCleanup:
    def test_sba_removes_tokens_from_graveyard(self):
        """Token in graveyard is removed by SBA cleanup."""
        from src.decks.duel_engine import _check_state_based_actions

        token = _creature(name="1/1 Token", is_token=True)
        state = _make_duel_state()
        state.game.players[0].graveyard.append(token)

        actions = _check_state_based_actions(state)

        assert len(state.game.players[0].graveyard) == 0
        assert any(a["action"] == "sba_token_cleanup" and a["zone"] == "graveyard" for a in actions)

    def test_sba_removes_tokens_from_exile(self):
        """Token in exile is removed by SBA cleanup."""
        from src.decks.duel_engine import _check_state_based_actions

        token = _creature(name="2/2 Token", is_token=True)
        state = _make_duel_state()
        state.game.players[0].exile.append(token)

        actions = _check_state_based_actions(state)

        assert len(state.game.players[0].exile) == 0
        assert any(a["action"] == "sba_token_cleanup" and a["zone"] == "exile" for a in actions)


# ---------------------------------------------------------------------------
# Trigger loop guard
# ---------------------------------------------------------------------------


class TestTriggerLoopGuard:
    def test_trigger_loop_guard_stops_at_max_depth(self):
        """Trigger loop guard prevents infinite loops at depth 100."""
        import src.decks.duel_engine as engine

        # Create a creature with an ETB trigger that would fire recursively
        c = _creature(
            name="Infinite",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ETB,
                    effect=TriggerEffect.GAIN_LIFE,
                    value=1,
                )
            ],
        )
        state = _make_duel_state(p0_battlefield=[c])

        # Simulate being at max depth
        old_depth = engine._trigger_depth
        engine._trigger_depth = 100
        try:
            # Should return without error (loop guard)
            engine._fire_triggers(state, "etb", c, 0)
            # Life should NOT have changed (trigger was blocked)
            assert state.game.players[0].life == 20
        finally:
            engine._trigger_depth = old_depth

    def test_trigger_loop_guard_resets_after_resolution(self):
        """Trigger depth counter resets after normal resolution (not sticky)."""
        import src.decks.duel_engine as engine

        c = _creature(name="Normal")
        state = _make_duel_state(p0_battlefield=[c])

        old_depth = engine._trigger_depth
        engine._fire_triggers(state, "etb", c, 0)
        assert engine._trigger_depth == old_depth


# ---------------------------------------------------------------------------
# ETB triggers via normalize_event
# ---------------------------------------------------------------------------


class TestETBTriggers:
    def test_etb_trigger_fires_on_cast(self):
        """ETB triggers fire correctly via normalize_event."""
        from src.decks.duel_engine import _fire_triggers

        c = _creature(
            name="Mulldrifter",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ETB,
                    effect=TriggerEffect.DRAW,
                    value=2,
                )
            ],
        )
        state = _make_duel_state(p0_battlefield=[c])
        # Put some cards in library to draw
        for i in range(3):
            state.game.players[0].library.append(_creature(name=f"Card{i}"))

        _fire_triggers(state, "etb", c, 0)

        # Should have drawn 2 cards
        assert len(state.game.players[0].hand) == 2

    def test_etb_alias_enters_the_battlefield(self):
        """The 'enters_the_battlefield' alias also works."""
        from src.decks.duel_engine import _fire_triggers

        c = _creature(
            name="ETBCard",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ETB,
                    effect=TriggerEffect.GAIN_LIFE,
                    value=3,
                )
            ],
        )
        state = _make_duel_state(p0_battlefield=[c])

        _fire_triggers(state, "enters_the_battlefield", c, 0)

        assert state.game.players[0].life == 23


# ---------------------------------------------------------------------------
# Upkeep triggers
# ---------------------------------------------------------------------------


class TestUpkeepTriggers:
    def test_upkeep_trigger_fires(self):
        """Upkeep triggers fire at start of turn for each permanent."""
        from src.decks.duel_engine import advance_turn

        c = _creature(
            name="Upkeep Drawer",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.UPKEEP,
                    effect=TriggerEffect.GAIN_LIFE,
                    value=2,
                )
            ],
        )
        state = _make_duel_state(p1_battlefield=[c])
        # Put a card in P1 library so the draw doesn't fail
        state.game.players[1].library.append(_creature(name="LibCard"))

        # advance_turn toggles to player 1
        advance_turn(state)

        # Player 1 should have gained 2 life from the upkeep trigger
        assert state.game.players[1].life == 22

    def test_upkeep_trigger_draws_card(self):
        """Upkeep trigger that draws a card actually draws."""
        from src.decks.duel_engine import advance_turn

        c = _creature(
            name="Phyrexian Arena",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.UPKEEP,
                    effect=TriggerEffect.DRAW,
                    value=1,
                )
            ],
        )
        state = _make_duel_state(p1_battlefield=[c])
        # Library needs cards: one for trigger draw + one for normal draw
        state.game.players[1].library.append(_creature(name="TriggerDraw"))
        state.game.players[1].library.append(_creature(name="NormalDraw"))

        advance_turn(state)

        # Player 1 should have drawn 2 cards (1 trigger + 1 normal turn draw)
        assert len(state.game.players[1].hand) == 2


# ---------------------------------------------------------------------------
# State-based actions run after trigger effects
# ---------------------------------------------------------------------------


class TestSBAAfterTriggers:
    def test_sba_runs_after_trigger_effects(self):
        """State-based actions run after trigger effects resolve."""
        from src.decks.duel_engine import _fire_triggers

        # A creature with an ETB trigger that deals damage (doesn't directly
        # cause SBA, but the SBA check runs after)
        trigger_card = _creature(
            name="ETBDamager",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ETB,
                    effect=TriggerEffect.DEAL_DAMAGE,
                    value=5,
                )
            ],
        )
        # A 0-toughness creature that should be cleaned up by SBA
        weak = _creature(name="ZeroTough", toughness="0")
        state = _make_duel_state(
            p0_battlefield=[trigger_card, weak],
        )

        _fire_triggers(state, "etb", trigger_card, 0)

        # The 0-toughness creature should have been destroyed by SBA
        remaining = [c.name for c in state.game.players[0].battlefield]
        assert "ZeroTough" not in remaining
        # Damage was dealt to opponent
        assert state.game.players[1].life == 15


# ---------------------------------------------------------------------------
# entered_turn on stack resolution
# ---------------------------------------------------------------------------


class TestEnteredTurn:
    def test_entered_turn_set_on_stack_resolve(self):
        """entered_turn is set when a permanent resolves from the stack."""
        from src.decks.duel_engine import DuelState, resolve_top_of_stack
        from src.decks.stack import GameStack, create_spell_item

        game = GameState(
            players=[PlayerState(), PlayerState()],
            turn=5,
            active_player=0,
            phase=Phase.MAIN1,
        )
        stack = GameStack()
        state = DuelState(game=game, stack=stack)

        # Create a creature card and put it on the stack
        card = _creature(name="StackCreature")
        item = create_spell_item(
            {
                "instance_id": card.instance_id,
                "name": card.name,
                "type_line": card.type_line,
                "oracle_text": "",
                "mana_cost": None,
            },
            0,
        )
        stack.push(item)
        state._stack_cards = {card.instance_id: card}

        resolve_top_of_stack(state)

        assert len(game.players[0].battlefield) == 1
        resolved = game.players[0].battlefield[0]
        assert resolved.entered_turn == 5


# ---------------------------------------------------------------------------
# Trigger effect: attacks
# ---------------------------------------------------------------------------


class TestAttacksTrigger:
    def test_attacks_trigger_fires(self):
        """Attack triggers fire when attackers are declared."""
        from src.decks.duel_engine import declare_attackers

        c = _creature(
            name="Goblin",
            instance_id="atk01",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ATTACKS,
                    effect=TriggerEffect.DEAL_DAMAGE,
                    value=1,
                )
            ],
        )
        state = _make_duel_state(p0_battlefield=[c])

        declare_attackers(state, ["atk01"])

        # Opponent should have taken 1 damage from attack trigger
        assert state.game.players[1].life == 19


# ---------------------------------------------------------------------------
# Trigger effects
# ---------------------------------------------------------------------------


class TestTriggerEffects:
    def test_trigger_draw_effect(self):
        """Draw trigger effect draws the correct number of cards."""
        from src.decks.duel_engine import _fire_triggers

        c = _creature(
            name="Drawer",
            triggers=[TriggerDef(event=TriggerEvent.ETB, effect=TriggerEffect.DRAW, value=3)],
        )
        state = _make_duel_state(p0_battlefield=[c])
        for i in range(5):
            state.game.players[0].library.append(_creature(name=f"Lib{i}"))

        _fire_triggers(state, "etb", c, 0)

        assert len(state.game.players[0].hand) == 3

    def test_trigger_deal_damage_effect(self):
        """Deal damage trigger reduces opponent life."""
        from src.decks.duel_engine import _fire_triggers

        c = _creature(
            name="Pinger",
            triggers=[
                TriggerDef(event=TriggerEvent.ETB, effect=TriggerEffect.DEAL_DAMAGE, value=3)
            ],
        )
        state = _make_duel_state(p0_battlefield=[c])

        _fire_triggers(state, "etb", c, 0)

        assert state.game.players[1].life == 17

    def test_trigger_gain_life_effect(self):
        """Gain life trigger increases player life."""
        from src.decks.duel_engine import _fire_triggers

        c = _creature(
            name="Healer",
            triggers=[TriggerDef(event=TriggerEvent.ETB, effect=TriggerEffect.GAIN_LIFE, value=4)],
        )
        state = _make_duel_state(p0_battlefield=[c])

        _fire_triggers(state, "etb", c, 0)

        assert state.game.players[0].life == 24

    def test_trigger_create_token_effect(self):
        """Create token trigger adds a token creature to the battlefield."""
        from src.decks.duel_engine import _fire_triggers

        c = _creature(
            name="TokenMaker",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ETB,
                    effect=TriggerEffect.CREATE_TOKEN,
                    value=1,
                    secondary_value=1,
                )
            ],
        )
        state = _make_duel_state(p0_battlefield=[c])

        _fire_triggers(state, "etb", c, 0)

        # Should have the original creature + the token
        bf = state.game.players[0].battlefield
        assert len(bf) == 2
        token = [card for card in bf if card.is_token]
        assert len(token) == 1
        assert token[0].power == "1"
        assert token[0].toughness == "1"
        assert token[0].entered_turn == state.game.turn

    def test_trigger_pump_adds_counters(self):
        """Pump trigger adds +1/+1 counters to the source card (persistent)."""
        from src.decks.duel_engine import _fire_triggers

        c = _creature(
            name="Pumper",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ETB,
                    effect=TriggerEffect.PUMP,
                    value=2,
                    secondary_value=2,
                )
            ],
        )
        state = _make_duel_state(p0_battlefield=[c])

        _fire_triggers(state, "etb", c, 0)

        assert c.counters.get("+1/+1", 0) == 2


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------


class TestBackwardCompat:
    def test_backward_compat_no_triggers(self):
        """Creatures without triggers work normally (no errors)."""
        from src.decks.duel_engine import _fire_triggers

        c = _creature(name="Vanilla Bear")
        state = _make_duel_state(p0_battlefield=[c])

        # Should not raise, should not change state
        _fire_triggers(state, "etb", c, 0)

        assert state.game.players[0].life == 20
        assert state.game.players[1].life == 20
        assert len(state.game.players[0].battlefield) == 1
