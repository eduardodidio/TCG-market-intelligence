"""Tests for AI awareness of summoning sickness, defender, equipment, and counters."""

from __future__ import annotations

from src.decks.ai_player import AIPlayer, _effective_power, _effective_toughness
from src.decks.game_state import CardInstance, GameState, Phase, PlayerState


def _creature(
    name: str = "Bear",
    power: str = "2",
    toughness: str = "2",
    instance_id: str | None = None,
    keywords: set | None = None,
    entered_turn: int = 0,
    tapped: bool = False,
    counters: dict | None = None,
    permanent_info: dict | None = None,
    attached_to: str | None = None,
) -> CardInstance:
    """Create a minimal creature CardInstance for testing."""
    return CardInstance(
        name=name,
        instance_id=instance_id or f"id-{name.lower().replace(' ', '-')}",
        type_line="Creature",
        power=power,
        toughness=toughness,
        cmc=2,
        keywords=keywords or set(),
        entered_turn=entered_turn,
        tapped=tapped,
        counters=counters or {},
        permanent_info=permanent_info or {},
        attached_to=attached_to,
    )


def _equipment(
    name: str = "Sword",
    instance_id: str | None = None,
    attached_to: str | None = None,
) -> CardInstance:
    """Create a minimal equipment CardInstance for testing."""
    return CardInstance(
        name=name,
        instance_id=instance_id or f"id-{name.lower().replace(' ', '-')}",
        type_line="Artifact - Equipment",
        cmc=2,
        keywords=set(),
        permanent_info={"is_equipment": True},
        attached_to=attached_to,
    )


def _land(name: str = "Forest", instance_id: str | None = None) -> CardInstance:
    return CardInstance(
        name=name,
        instance_id=instance_id or f"id-{name.lower()}",
        type_line="Basic Land - Forest",
        is_land=True,
        cmc=0,
        keywords=set(),
    )


def _make_player(battlefield: list[CardInstance] | None = None) -> PlayerState:
    return PlayerState(
        life=20,
        battlefield=battlefield or [],
    )


def _make_game(
    player: PlayerState,
    opponent: PlayerState | None = None,
    turn: int = 3,
) -> GameState:
    if opponent is None:
        opponent = _make_player()
    return GameState(
        players=[player, opponent],
        turn=turn,
        phase=Phase.MAIN1,
    )


# -----------------------------------------------------------------------
# 1. Summoning sickness — basic AI
# -----------------------------------------------------------------------


class TestSummoningSickness:
    def test_ai_skips_sick_creatures_on_attack(self):
        """Creature that entered this turn (no haste) should not attack."""
        sick = _creature(name="SickBear", entered_turn=3)
        player = _make_player(battlefield=[sick])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=3)

        assert len(decisions) == 0

    def test_ai_attacks_with_haste_creatures(self):
        """Creature with haste can attack the turn it enters."""
        hasty = _creature(
            name="HastyGoblin",
            entered_turn=3,
            keywords={"haste"},
        )
        player = _make_player(battlefield=[hasty])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=3)

        assert len(decisions) == 1
        assert decisions[0].card_name == "HastyGoblin"

    def test_ai_attacks_creature_from_previous_turn(self):
        """Creature from a previous turn can attack normally."""
        ready = _creature(name="OldBear", entered_turn=2)
        player = _make_player(battlefield=[ready])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=3)

        assert len(decisions) == 1
        assert decisions[0].card_name == "OldBear"

    def test_ai_mixed_sick_and_ready_creatures(self):
        """Only the ready creature (and haste creature) attack."""
        ready = _creature(name="OldBear", entered_turn=1, instance_id="id-old")
        sick = _creature(name="NewBear", entered_turn=3, instance_id="id-new")
        hasty = _creature(
            name="HastyGob",
            entered_turn=3,
            keywords={"haste"},
            instance_id="id-hasty",
        )
        player = _make_player(battlefield=[ready, sick, hasty])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=3)

        names = {d.card_name for d in decisions}
        assert names == {"OldBear", "HastyGob"}

    def test_plan_attacks_current_turn_zero_backward_compat(self):
        """With current_turn=0 (default), no sickness check — everything attacks."""
        sick = _creature(name="SickBear", entered_turn=3)
        player = _make_player(battlefield=[sick])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=0)

        assert len(decisions) == 1

    def test_ai_intermediate_respects_sickness(self):
        """Intermediate AI also filters out summoning-sick creatures."""
        sick = _creature(name="SickBear", entered_turn=5)
        ready = _creature(name="OldBear", entered_turn=2, instance_id="id-old")
        player = _make_player(battlefield=[sick, ready])
        opponent = _make_player()

        ai = AIPlayer(difficulty="intermediate")
        decisions = ai._plan_attacks_intermediate(player, opponent, current_turn=5)

        names = {d.card_name for d in decisions}
        assert "SickBear" not in names
        assert "OldBear" in names


# -----------------------------------------------------------------------
# 2. Defender awareness
# -----------------------------------------------------------------------


class TestDefenderAwareness:
    def test_ai_never_attacks_with_defender(self):
        """Creature with defender keyword should not attack."""
        wall = _creature(
            name="Wall of Stone",
            power="0",
            toughness="7",
            keywords={"defender"},
        )
        player = _make_player(battlefield=[wall])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=3)

        assert len(decisions) == 0

    def test_ai_attacks_non_defender_alongside_defender(self):
        """Non-defender attacks while defender stays back."""
        wall = _creature(
            name="Wall",
            power="0",
            toughness="5",
            keywords={"defender"},
            instance_id="id-wall",
        )
        bear = _creature(name="Bear", instance_id="id-bear")
        player = _make_player(battlefield=[wall, bear])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=3)

        assert len(decisions) == 1
        assert decisions[0].card_name == "Bear"

    def test_ai_uses_defender_as_blocker(self):
        """Defender should be prioritized as a blocker (higher score)."""
        wall = _creature(
            name="Wall",
            power="0",
            toughness="5",
            keywords={"defender"},
            instance_id="id-wall",
        )
        bear = _creature(name="Bear", instance_id="id-bear")
        attacker = _creature(
            name="Attacker",
            power="3",
            toughness="3",
            instance_id="id-attacker",
        )
        player = _make_player(battlefield=[wall, bear])
        opponent = _make_player(battlefield=[attacker])
        state = _make_game(player, opponent, turn=3)

        ai = AIPlayer(difficulty="intermediate")
        blocks = ai._plan_blocks_intermediate(state, 0, ["id-attacker"])

        # Wall should be chosen as blocker (defender bonus)
        if "id-attacker" in blocks:
            assert "id-wall" in blocks["id-attacker"]


# -----------------------------------------------------------------------
# 3. Counter awareness
# -----------------------------------------------------------------------


class TestCounterAwareness:
    def test_effective_power_with_plus_counters(self):
        card = _creature(power="2", counters={"+1/+1": 3})
        assert _effective_power(card) == 5

    def test_effective_power_with_minus_counters(self):
        card = _creature(power="3", counters={"-1/-1": 2})
        assert _effective_power(card) == 1

    def test_effective_power_floor_at_zero(self):
        card = _creature(power="1", counters={"-1/-1": 5})
        assert _effective_power(card) == 0

    def test_effective_toughness_with_counters(self):
        card = _creature(toughness="2", counters={"+1/+1": 2})
        assert _effective_toughness(card) == 4

    def test_ai_considers_counters_for_power(self):
        """AI uses effective power (with counters) for attack priority."""
        pumped = _creature(
            name="PumpedBear",
            power="2",
            toughness="2",
            counters={"+1/+1": 3},
            instance_id="id-pumped",
        )
        normal = _creature(
            name="NormalBear",
            power="2",
            toughness="2",
            instance_id="id-normal",
        )
        player = _make_player(battlefield=[pumped, normal])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=3)

        # Both should attack, but pumped bear has higher priority
        pumped_d = next(d for d in decisions if d.card_name == "PumpedBear")
        normal_d = next(d for d in decisions if d.card_name == "NormalBear")
        assert pumped_d.priority > normal_d.priority

    def test_ai_counter_aware_threat_evaluation(self):
        """_evaluate_threat should include counters in its scoring."""
        ai = AIPlayer(difficulty="intermediate")
        pumped = _creature(power="2", toughness="2", counters={"+1/+1": 3})
        normal = _creature(power="2", toughness="2")

        assert ai._evaluate_threat(pumped) > ai._evaluate_threat(normal)


# -----------------------------------------------------------------------
# 4. Equipment awareness
# -----------------------------------------------------------------------


class TestEquipmentAwareness:
    def test_ai_plans_equipment_to_best_creature(self):
        """Equipment should be planned to attach to highest-power creature."""
        big = _creature(name="Dragon", power="5", toughness="5", instance_id="id-dragon")
        small = _creature(name="Goblin", power="1", toughness="1", instance_id="id-goblin")
        sword = _equipment(name="Sword", instance_id="id-sword")
        player = _make_player(battlefield=[small, big, sword])

        ai = AIPlayer(difficulty="intermediate")
        decisions = ai._plan_equipment(player)

        assert len(decisions) == 1
        assert decisions[0].action == "equip"
        assert decisions[0].card_name == "Sword"
        assert decisions[0].target_zone == "id-dragon"

    def test_ai_no_equipment_when_no_creatures(self):
        """No equip decisions if no creatures on battlefield."""
        sword = _equipment(name="Sword")
        player = _make_player(battlefield=[sword])

        ai = AIPlayer(difficulty="intermediate")
        decisions = ai._plan_equipment(player)

        assert len(decisions) == 0

    def test_ai_no_equipment_when_all_attached(self):
        """No equip decisions if all equipment is already attached."""
        bear = _creature(name="Bear", instance_id="id-bear")
        sword = _equipment(name="Sword", attached_to="id-bear")
        player = _make_player(battlefield=[bear, sword])

        ai = AIPlayer(difficulty="intermediate")
        decisions = ai._plan_equipment(player)

        assert len(decisions) == 0

    def test_ai_basic_ignores_equipment(self):
        """Basic AI plan_turn does not include equip decisions."""
        bear = _creature(name="Bear", instance_id="id-bear")
        sword = _equipment(name="Sword", instance_id="id-sword")
        land = _land()
        player = _make_player(battlefield=[bear, sword, land])
        state = _make_game(player, turn=3)

        ai = AIPlayer(difficulty="basic")
        plan = ai.plan_turn(state, player_idx=0)

        equip_decisions = [d for d in plan.decisions if d.action == "equip"]
        assert len(equip_decisions) == 0


# -----------------------------------------------------------------------
# 5. Edge cases
# -----------------------------------------------------------------------


class TestEdgeCases:
    def test_ai_handles_empty_battlefield(self):
        """No crash on empty battlefield."""
        player = _make_player(battlefield=[])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=3)

        assert decisions == []

    def test_ai_handles_only_lands(self):
        """No crash when battlefield has only lands."""
        player = _make_player(battlefield=[_land()])

        ai = AIPlayer(difficulty="basic")
        decisions = ai._plan_attacks(player, current_turn=3)

        assert decisions == []

    def test_can_attack_tapped_creature(self):
        """Tapped creatures cannot attack."""
        tapped = _creature(name="TappedBear", tapped=True)
        assert AIPlayer._can_attack(tapped, current_turn=3) is False

    def test_can_attack_defender(self):
        """Defenders cannot attack."""
        wall = _creature(name="Wall", keywords={"defender"})
        assert AIPlayer._can_attack(wall, current_turn=3) is False

    def test_can_attack_haste_on_entry_turn(self):
        """Haste overrides summoning sickness."""
        hasty = _creature(name="Hasty", entered_turn=3, keywords={"haste"})
        assert AIPlayer._can_attack(hasty, current_turn=3) is True

    def test_can_attack_normal_creature(self):
        """Normal creature from previous turn can attack."""
        normal = _creature(name="Bear", entered_turn=1)
        assert AIPlayer._can_attack(normal, current_turn=3) is True
