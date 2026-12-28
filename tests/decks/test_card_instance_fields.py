"""Tests for CardInstance entered_turn and is_token fields (F218-T01)."""

from __future__ import annotations

from src.decks.game_actions import cast_spell, move_card, play_land
from src.decks.game_state import CardInstance, GameState, Phase, PlayerState


def _make_state(turn: int = 1) -> GameState:
    """Create a minimal GameState with one player at the given turn."""
    state = GameState(
        players=[PlayerState()],
        turn=turn,
        phase=Phase.MAIN1,
    )
    return state


def _land_card(name: str = "Forest") -> CardInstance:
    return CardInstance(name=name, is_land=True)


def _spell_card(name: str = "Llanowar Elves", cmc: int = 1) -> CardInstance:
    return CardInstance(name=name, cmc=cmc)


# --- Default values ---


def test_default_entered_turn_is_zero():
    ci = CardInstance()
    assert ci.entered_turn == 0


def test_default_is_token_is_false():
    ci = CardInstance()
    assert ci.is_token is False


# --- to_dict ---


def test_to_dict_includes_entered_turn():
    ci = CardInstance(entered_turn=5)
    d = ci.to_dict()
    assert "entered_turn" in d
    assert d["entered_turn"] == 5


def test_to_dict_includes_is_token():
    ci = CardInstance(is_token=True)
    d = ci.to_dict()
    assert "is_token" in d
    assert d["is_token"] is True


# --- play_land sets entered_turn ---


def test_play_land_sets_entered_turn():
    state = _make_state(turn=3)
    card = _land_card()
    state.current_player.hand.append(card)
    play_land(state, card.instance_id)
    bf = state.current_player.battlefield
    assert len(bf) == 1
    assert bf[0].entered_turn == 3


# --- cast_spell sets entered_turn ---


def test_cast_spell_sets_entered_turn():
    state = _make_state(turn=4)
    card = _spell_card()
    state.current_player.hand.append(card)
    cast_spell(state, card.instance_id)
    bf = state.current_player.battlefield
    assert len(bf) == 1
    assert bf[0].entered_turn == 4


# --- move_card to battlefield sets entered_turn ---


def test_move_card_to_battlefield_sets_entered_turn():
    state = _make_state(turn=6)
    card = _spell_card("Reanimate Target")
    state.current_player.graveyard.append(card)
    move_card(state, card.instance_id, "battlefield")
    bf = state.current_player.battlefield
    assert len(bf) == 1
    assert bf[0].entered_turn == 6


def test_move_card_to_non_battlefield_does_not_set_entered_turn():
    state = _make_state(turn=5)
    card = _spell_card("Some Card")
    card.entered_turn = 0
    state.current_player.battlefield.append(card)
    move_card(state, card.instance_id, "graveyard")
    gy = state.current_player.graveyard
    assert len(gy) == 1
    # entered_turn stays at whatever it was (not updated for non-battlefield zones)
    assert gy[0].entered_turn == 0


# --- Token creation ---


def test_token_has_is_token_true():
    token = CardInstance(name="Soldier Token", is_token=True)
    assert token.is_token is True
    assert token.to_dict()["is_token"] is True


# --- Snapshot round-trip ---


def test_snapshot_preserves_entered_turn():
    state = _make_state(turn=7)
    card = CardInstance(name="Test Card", entered_turn=7)
    state.current_player.battlefield.append(card)

    snap = state.snapshot()
    # Modify state to verify restore works
    state.current_player.battlefield[0].entered_turn = 0
    state.restore_snapshot(snap)
    assert state.current_player.battlefield[0].entered_turn == 7


def test_snapshot_preserves_is_token():
    state = _make_state(turn=1)
    token = CardInstance(name="Token", is_token=True)
    state.current_player.battlefield.append(token)

    snap = state.snapshot()
    state.current_player.battlefield[0].is_token = False
    state.restore_snapshot(snap)
    assert state.current_player.battlefield[0].is_token is True
