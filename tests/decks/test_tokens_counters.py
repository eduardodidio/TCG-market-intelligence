"""Tests for token creation and counter-aware P/T (F218-T04)."""

from __future__ import annotations

from src.decks.duel_engine import (
    DuelState,
    _check_state_based_actions,
    _get_power,
    _get_toughness,
    add_counters,
    advance_turn,
    create_token_on_battlefield,
    remove_counters,
)
from src.decks.game_state import CardInstance, GameState, Phase, PlayerState


def _make_duel(turn: int = 1) -> DuelState:
    """Create a minimal DuelState for testing."""
    game = GameState(
        players=[PlayerState(life=40), PlayerState(life=40)],
        turn=turn,
        active_player=0,
        phase=Phase.MAIN1,
    )
    return DuelState(game=game)


def _make_creature(
    name: str = "Bear",
    power: str = "2",
    toughness: str = "2",
    **kwargs,
) -> CardInstance:
    return CardInstance(
        name=name,
        type_line="Creature - Bear",
        power=power,
        toughness=toughness,
        **kwargs,
    )


# -----------------------------------------------------------------------
# Counter-aware P/T
# -----------------------------------------------------------------------


class TestGetPowerWithCounters:
    def test_plus_counters_increase_power(self):
        card = _make_creature(power="2", toughness="2")
        card.counters["+1/+1"] = 3
        assert _get_power(card) == 5

    def test_minus_counters_decrease_power(self):
        card = _make_creature(power="3", toughness="3")
        card.counters["-1/-1"] = 2
        assert _get_power(card) == 1

    def test_power_floor_at_zero(self):
        card = _make_creature(power="1", toughness="3")
        card.counters["-1/-1"] = 5
        assert _get_power(card) == 0  # max(0, 1 - 5) = 0

    def test_counters_plus_buffs_stack(self):
        card = _make_creature(power="2", toughness="2")
        card.counters["+1/+1"] = 2
        buff_map = {card.instance_id: (1, 1, set())}
        assert _get_power(card, buff_map) == 5  # 2 + 2 + 1

    def test_pump_power_temporary_counter(self):
        card = _make_creature(power="2", toughness="2")
        card.counters["pump_power"] = 3
        assert _get_power(card) == 5


class TestGetToughnessWithCounters:
    def test_plus_counters_increase_toughness(self):
        card = _make_creature(power="2", toughness="2")
        card.counters["+1/+1"] = 3
        assert _get_toughness(card) == 5

    def test_minus_counters_can_go_negative(self):
        """Toughness CAN go below 0 -- creatures die to SBA."""
        card = _make_creature(power="2", toughness="1")
        card.counters["-1/-1"] = 3
        assert _get_toughness(card) == -2

    def test_counters_plus_buffs_stack(self):
        card = _make_creature(power="2", toughness="2")
        card.counters["+1/+1"] = 1
        buff_map = {card.instance_id: (0, 2, set())}
        assert _get_toughness(card, buff_map) == 5  # 2 + 1 + 2

    def test_pump_toughness_temporary_counter(self):
        card = _make_creature(power="2", toughness="2")
        card.counters["pump_toughness"] = 2
        assert _get_toughness(card) == 4


# -----------------------------------------------------------------------
# Counter manipulation utilities
# -----------------------------------------------------------------------


class TestAddCounters:
    def test_add_counters_basic(self):
        card = _make_creature()
        add_counters(card, "+1/+1", 3)
        assert card.counters["+1/+1"] == 3

    def test_add_counters_stacks(self):
        card = _make_creature()
        add_counters(card, "+1/+1", 2)
        add_counters(card, "+1/+1", 1)
        assert card.counters["+1/+1"] == 3

    def test_add_counters_default_one(self):
        card = _make_creature()
        add_counters(card, "+1/+1")
        assert card.counters["+1/+1"] == 1


class TestRemoveCounters:
    def test_remove_counters_basic(self):
        card = _make_creature()
        card.counters["+1/+1"] = 3
        remove_counters(card, "+1/+1", 1)
        assert card.counters["+1/+1"] == 2

    def test_remove_counters_cant_go_negative(self):
        card = _make_creature()
        card.counters["+1/+1"] = 1
        remove_counters(card, "+1/+1", 5)
        assert "+1/+1" not in card.counters

    def test_remove_counters_cleans_up_zero(self):
        card = _make_creature()
        card.counters["+1/+1"] = 2
        remove_counters(card, "+1/+1", 2)
        assert "+1/+1" not in card.counters

    def test_remove_nonexistent_counter(self):
        card = _make_creature()
        remove_counters(card, "loyalty", 1)
        assert "loyalty" not in card.counters


# -----------------------------------------------------------------------
# Token creation
# -----------------------------------------------------------------------


class TestCreateTokenOnBattlefield:
    def test_creates_token_on_battlefield(self):
        state = _make_duel(turn=3)
        token = create_token_on_battlefield(
            state,
            player_idx=0,
            name="Zombie Token",
            power=2,
            toughness=2,
        )
        assert token in state.game.players[0].battlefield

    def test_token_has_is_token_true(self):
        state = _make_duel()
        token = create_token_on_battlefield(
            state,
            player_idx=0,
            name="Zombie Token",
            power=2,
            toughness=2,
        )
        assert token.is_token is True

    def test_token_has_correct_power_toughness(self):
        state = _make_duel()
        token = create_token_on_battlefield(
            state,
            player_idx=0,
            name="Soldier",
            power=1,
            toughness=1,
        )
        assert token.power == "1"
        assert token.toughness == "1"

    def test_token_has_entered_turn(self):
        state = _make_duel(turn=5)
        token = create_token_on_battlefield(
            state,
            player_idx=0,
            name="Spirit",
            power=1,
            toughness=1,
        )
        assert token.entered_turn == 5

    def test_token_has_type_line(self):
        state = _make_duel()
        token = create_token_on_battlefield(
            state,
            player_idx=0,
            name="Zombie",
            power=2,
            toughness=2,
            type_line="Creature Token - Zombie",
        )
        assert token.type_line == "Creature Token - Zombie"

    def test_token_default_type_line(self):
        state = _make_duel()
        token = create_token_on_battlefield(
            state,
            player_idx=0,
            name="Token",
            power=1,
            toughness=1,
        )
        assert token.type_line == "Creature Token"

    def test_token_has_keywords(self):
        state = _make_duel()
        token = create_token_on_battlefield(
            state,
            player_idx=0,
            name="Spirit",
            power=1,
            toughness=1,
            keywords={"flying"},
        )
        assert "flying" in token.keywords

    def test_token_cmc_is_zero(self):
        state = _make_duel()
        token = create_token_on_battlefield(
            state,
            player_idx=0,
            name="Token",
            power=3,
            toughness=3,
        )
        assert token.cmc == 0


class TestTokenRemovedFromGraveyardBySBA:
    def test_token_removed_from_graveyard(self):
        state = _make_duel()
        player = state.game.players[0]
        # Place a token directly in graveyard
        token = CardInstance(
            name="Dead Token",
            type_line="Creature Token",
            power="1",
            toughness="1",
            is_token=True,
        )
        player.graveyard.append(token)
        _check_state_based_actions(state)
        assert token not in player.graveyard

    def test_token_removed_from_exile(self):
        state = _make_duel()
        player = state.game.players[0]
        token = CardInstance(
            name="Exiled Token",
            type_line="Creature Token",
            power="1",
            toughness="1",
            is_token=True,
        )
        player.exile.append(token)
        _check_state_based_actions(state)
        assert token not in player.exile


# -----------------------------------------------------------------------
# SBA: creature with enough -1/-1 counters dies
# -----------------------------------------------------------------------


class TestSBACounterKill:
    def test_creature_with_zero_toughness_dies(self):
        state = _make_duel()
        creature = _make_creature(power="2", toughness="2")
        creature.counters["-1/-1"] = 2  # toughness becomes 0
        state.game.players[0].battlefield.append(creature)
        _check_state_based_actions(state)
        assert creature not in state.game.players[0].battlefield
        assert creature in state.game.players[0].graveyard

    def test_creature_with_negative_toughness_dies(self):
        state = _make_duel()
        creature = _make_creature(power="1", toughness="1")
        creature.counters["-1/-1"] = 3
        state.game.players[0].battlefield.append(creature)
        _check_state_based_actions(state)
        assert creature not in state.game.players[0].battlefield

    def test_creature_with_positive_toughness_survives(self):
        state = _make_duel()
        creature = _make_creature(power="3", toughness="3")
        creature.counters["-1/-1"] = 1  # toughness = 2, survives
        state.game.players[0].battlefield.append(creature)
        _check_state_based_actions(state)
        assert creature in state.game.players[0].battlefield


# -----------------------------------------------------------------------
# Pump trigger uses +1/+1 counters (persistent)
# -----------------------------------------------------------------------


class TestPumpCountersPersist:
    def test_plus_counters_persist_across_turns(self):
        """Verify +1/+1 counters are NOT cleared at turn start."""
        state = _make_duel(turn=1)
        creature = _make_creature()
        creature.counters["+1/+1"] = 2
        state.game.players[0].battlefield.append(creature)
        # Also put creature on player 1's side so advance_turn works
        state.game.players[1].battlefield.append(_make_creature(name="Other"))

        advance_turn(state)  # Switch to player 1
        # +1/+1 counters on player 0's creature should persist
        assert creature.counters.get("+1/+1", 0) == 2

    def test_pump_temporary_counters_cleared_at_turn(self):
        """pump_power/pump_toughness are cleared at start of turn."""
        state = _make_duel(turn=1)
        creature = _make_creature()
        creature.counters["pump_power"] = 3
        creature.counters["pump_toughness"] = 2
        # Place on player 1's battlefield (they become active after advance)
        state.game.players[1].battlefield.append(creature)

        advance_turn(state)  # Switch to player 1
        assert "pump_power" not in creature.counters
        assert "pump_toughness" not in creature.counters
