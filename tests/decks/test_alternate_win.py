"""Tests for alternate win/lose conditions: WIN_GAME and LOSE_GAME trigger effects.

Covers F218-T13: "Win/Lose the Game" Card Effects.
"""

from __future__ import annotations

from src.decks.duel_engine import DuelState, _fire_triggers
from src.decks.game_state import CardInstance, GameState, Phase, PlayerState
from src.decks.triggers import (
    TriggerDef,
    TriggerEffect,
    TriggerEvent,
    parse_triggers,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_card(
    name: str = "Bear",
    power: str = "2",
    toughness: str = "2",
    type_line: str = "Creature",
    oracle_text: str | None = None,
    triggers: list[TriggerDef] | None = None,
) -> CardInstance:
    ci = CardInstance(
        name=name,
        power=power,
        toughness=toughness,
        type_line=type_line,
        cmc=2,
        is_land=False,
        card_data={"oracle_text": oracle_text or ""},
    )
    if triggers is not None:
        ci.triggers = triggers
    return ci


def _make_duel(
    p0_life: int = 20,
    p1_life: int = 20,
    p0_battlefield: list[CardInstance] | None = None,
    p1_battlefield: list[CardInstance] | None = None,
    active_player: int = 0,
) -> DuelState:
    game = GameState(
        players=[
            PlayerState(
                life=p0_life,
                battlefield=p0_battlefield or [],
                library=[_make_card(name=f"Card{i}") for i in range(10)],
            ),
            PlayerState(
                life=p1_life,
                battlefield=p1_battlefield or [],
                library=[_make_card(name=f"Card{i}") for i in range(10)],
            ),
        ],
        turn=1,
        active_player=active_player,
        phase=Phase.MAIN1,
    )
    return DuelState(game=game)


# ---------------------------------------------------------------------------
# Parse tests
# ---------------------------------------------------------------------------


class TestParseWinLoseTriggers:
    def test_parse_win_the_game_oracle(self):
        """Oracle text 'you win the game' parses to WIN_GAME effect."""
        oracle = "When Thassa's Oracle enters the battlefield, you win the game."
        triggers = parse_triggers(oracle)
        assert len(triggers) >= 1
        win_triggers = [t for t in triggers if t.effect == TriggerEffect.WIN_GAME]
        assert len(win_triggers) == 1
        assert win_triggers[0].event == TriggerEvent.ETB
        assert win_triggers[0].value == 0  # no life threshold

    def test_parse_lose_the_game_oracle(self):
        """Oracle text 'that player loses the game' parses to LOSE_GAME."""
        oracle = "When Door to Nothingness enters the battlefield, that player loses the game."
        triggers = parse_triggers(oracle)
        assert len(triggers) >= 1
        lose_triggers = [t for t in triggers if t.effect == TriggerEffect.LOSE_GAME]
        assert len(lose_triggers) == 1
        assert lose_triggers[0].event == TriggerEvent.ETB

    def test_parse_target_player_loses(self):
        """Oracle text 'target player loses the game' also parses to LOSE_GAME."""
        oracle = "When Doom Bringer enters the battlefield, target player loses the game."
        triggers = parse_triggers(oracle)
        lose_triggers = [t for t in triggers if t.effect == TriggerEffect.LOSE_GAME]
        assert len(lose_triggers) == 1

    def test_parse_conditional_life_threshold(self):
        """Felidar Sovereign style: upkeep + life threshold."""
        oracle = "At the beginning of your upkeep, if you have 40 or more life, you win the game."
        triggers = parse_triggers(oracle)
        assert len(triggers) >= 1
        win_triggers = [t for t in triggers if t.effect == TriggerEffect.WIN_GAME]
        assert len(win_triggers) == 1
        assert win_triggers[0].event == TriggerEvent.UPKEEP
        assert win_triggers[0].value == 40  # life threshold


# ---------------------------------------------------------------------------
# Engine tests
# ---------------------------------------------------------------------------


class TestWinGameTrigger:
    def test_win_game_etb_trigger(self):
        """Creature with 'you win the game' ETB trigger causes game win."""
        win_card = _make_card(
            name="Thassa's Oracle",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ETB,
                    effect=TriggerEffect.WIN_GAME,
                    value=0,
                ),
            ],
        )
        state = _make_duel(p0_battlefield=[win_card])
        _fire_triggers(state, "etb", win_card, 0)

        assert state.game_over is True
        assert state.winner == 0
        assert state.game.game_over is True
        assert state.game.winner == 0

    def test_lose_game_effect(self):
        """LOSE_GAME trigger causes the controlling player to lose."""
        doom_card = _make_card(
            name="Door to Nothingness",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ETB,
                    effect=TriggerEffect.LOSE_GAME,
                    value=0,
                    self_only=False,
                ),
            ],
        )
        state = _make_duel(p0_battlefield=[doom_card])
        # Player 0 activates Door — Player 0 "loses" (opponent wins)
        _fire_triggers(state, "etb", doom_card, 0)

        assert state.game_over is True
        assert state.winner == 1  # opponent wins
        assert state.game.winner == 1

    def test_conditional_win_life_met(self):
        """Upkeep trigger with life threshold met -> player wins."""
        sovereign = _make_card(
            name="Felidar Sovereign",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.UPKEEP,
                    effect=TriggerEffect.WIN_GAME,
                    value=40,
                ),
            ],
        )
        state = _make_duel(p0_life=42, p0_battlefield=[sovereign])
        _fire_triggers(state, "upkeep", sovereign, 0)

        assert state.game_over is True
        assert state.winner == 0

    def test_conditional_win_life_not_met(self):
        """Upkeep trigger with life threshold NOT met -> no win."""
        sovereign = _make_card(
            name="Felidar Sovereign",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.UPKEEP,
                    effect=TriggerEffect.WIN_GAME,
                    value=40,
                ),
            ],
        )
        state = _make_duel(p0_life=20, p0_battlefield=[sovereign])
        _fire_triggers(state, "upkeep", sovereign, 0)

        assert state.game_over is not True
        assert state.winner is None

    def test_game_stops_after_win(self):
        """After a win trigger, game_over stays True — further triggers don't undo it."""
        win_card = _make_card(
            name="Win Card",
            triggers=[
                TriggerDef(
                    event=TriggerEvent.ETB,
                    effect=TriggerEffect.WIN_GAME,
                    value=0,
                ),
            ],
        )
        state = _make_duel(p0_battlefield=[win_card])
        _fire_triggers(state, "etb", win_card, 0)

        assert state.game_over is True
        assert state.winner == 0

        # Fire another trigger — game state should remain
        bear = _make_card(name="Bear")
        _fire_triggers(state, "etb", bear, 1)
        assert state.game_over is True
        assert state.winner == 0

    def test_backward_compat_no_win_text(self):
        """Creatures without win/lose text work normally — no game-over side effects."""
        bear = _make_card(name="Grizzly Bears", oracle_text="")
        state = _make_duel(p0_battlefield=[bear])
        _fire_triggers(state, "etb", bear, 0)

        assert state.game_over is not True
        assert state.winner is None
