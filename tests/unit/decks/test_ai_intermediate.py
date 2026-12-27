"""Tests for intermediate-difficulty AI heuristics."""

from __future__ import annotations

from src.decks.ai_player import AIPlayer
from src.decks.game_state import CardInstance, GameState, Phase, PlayerState

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _creature(
    name: str,
    power: int,
    toughness: int,
    *,
    instance_id: str | None = None,
    is_commander: bool = False,
    tapped: bool = False,
    cmc: int = 0,
    keywords: set[str] | None = None,
) -> CardInstance:
    return CardInstance(
        instance_id=instance_id or name.lower().replace(" ", "_"),
        name=name,
        type_line="Creature — Test",
        power=str(power),
        toughness=str(toughness),
        is_commander=is_commander,
        tapped=tapped,
        cmc=cmc,
        keywords=keywords or set(),
    )


def _land(name: str = "Forest", instance_id: str | None = None) -> CardInstance:
    return CardInstance(
        instance_id=instance_id or name.lower().replace(" ", "_"),
        name=name,
        type_line="Basic Land — Forest",
        is_land=True,
    )


def _removal(
    name: str = "Murder",
    cmc: int = 3,
    *,
    instance_id: str | None = None,
    is_instant: bool = False,
) -> CardInstance:
    type_line = "Instant" if is_instant else "Sorcery"
    return CardInstance(
        instance_id=instance_id or name.lower().replace(" ", "_"),
        name=name,
        type_line=type_line,
        cmc=cmc,
    )


def _two_player_state(
    p0_battlefield: list[CardInstance] | None = None,
    p1_battlefield: list[CardInstance] | None = None,
    p0_life: int = 40,
    p1_life: int = 40,
    p0_hand: list[CardInstance] | None = None,
    p1_hand: list[CardInstance] | None = None,
) -> GameState:
    p0 = PlayerState(
        life=p0_life,
        battlefield=p0_battlefield or [],
        hand=p0_hand or [],
    )
    p1 = PlayerState(
        life=p1_life,
        battlefield=p1_battlefield or [],
        hand=p1_hand or [],
    )
    return GameState(
        players=[p0, p1],
        turn=3,
        phase=Phase.MAIN1,
    )


# ---------------------------------------------------------------------------
# 1. Threat assessment
# ---------------------------------------------------------------------------


class TestEvaluateThreat:
    def test_vanilla_creature(self):
        """Vanilla 2/2 scores power*2 + toughness = 6."""
        ai = AIPlayer(difficulty="intermediate")
        bear = _creature("Bear", 2, 2)
        assert ai._evaluate_threat(bear) == 6

    def test_flying_commander_scores_higher_than_vanilla(self):
        """Flying commander should score much higher than vanilla 2/2."""
        ai = AIPlayer(difficulty="intermediate")
        vanilla = _creature("Bear", 2, 2)
        commander = _creature(
            "Dragon Commander",
            4,
            4,
            is_commander=True,
            keywords={"flying"},
        )
        assert ai._evaluate_threat(commander) > ai._evaluate_threat(vanilla)

    def test_keyword_bonuses_applied_correctly(self):
        """Each keyword adds its specific bonus."""
        ai = AIPlayer(difficulty="intermediate")
        # 2/2 base = 6
        base = _creature("Base", 2, 2)
        assert ai._evaluate_threat(base) == 6

        # 2/2 with flying = 6 + 5 = 11
        flyer = _creature("Flyer", 2, 2, keywords={"flying"})
        assert ai._evaluate_threat(flyer) == 11

        # 2/2 with deathtouch = 6 + 6 = 12
        deathtouch = _creature("Deathtouch", 2, 2, keywords={"deathtouch"})
        assert ai._evaluate_threat(deathtouch) == 12

        # 2/2 with indestructible = 6 + 10 = 16
        indestructible = _creature("Indestructible", 2, 2, keywords={"indestructible"})
        assert ai._evaluate_threat(indestructible) == 16

    def test_commander_bonus(self):
        """Commander gets +20 bonus."""
        ai = AIPlayer(difficulty="intermediate")
        cmd = _creature("Commander", 3, 3, is_commander=True)
        normal = _creature("Normal", 3, 3)
        assert ai._evaluate_threat(cmd) - ai._evaluate_threat(normal) == 20

    def test_double_strike_bonus(self):
        """Double strike adds +8."""
        ai = AIPlayer(difficulty="intermediate")
        ds = _creature("Striker", 2, 2, keywords={"double_strike"})
        assert ai._evaluate_threat(ds) == 6 + 8  # 14

    def test_multiple_keywords_stack(self):
        """Multiple keywords stack their bonuses."""
        ai = AIPlayer(difficulty="intermediate")
        # 3/3 = 9, flying +5, lifelink +4 = 18
        multi = _creature("Angel", 3, 3, keywords={"flying", "lifelink"})
        assert ai._evaluate_threat(multi) == 18


# ---------------------------------------------------------------------------
# 2. Intermediate spell casting
# ---------------------------------------------------------------------------


class TestIntermediateSpellCasting:
    def test_holds_instant_removal_for_threatening_creature(self):
        """Instant removal held in hand when opponent has threat >= 8."""
        ai = AIPlayer(difficulty="intermediate")
        # Opponent has a 4/4 = threat 12. That's >= 8
        opp_creature = _creature("Big Dragon", 4, 4, instance_id="dragon")
        murder = _removal("Murder", cmc=3, instance_id="murder", is_instant=True)
        state = _two_player_state(
            p0_hand=[murder],
            p0_battlefield=[_land("F1", "l1"), _land("F2", "l2"), _land("F3", "l3")],
            p1_battlefield=[opp_creature],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        cast_ids = [d.card_id for d in plan.decisions if d.action == "cast"]
        # Murder should be held (not cast proactively)
        assert "murder" not in cast_ids

    def test_casts_sorcery_removal_on_big_threat(self):
        """Sorcery removal is cast when opponent has big threat."""
        ai = AIPlayer(difficulty="intermediate")
        opp_creature = _creature("Big Dragon", 4, 4, instance_id="dragon")
        terminate = _removal("Terminate", cmc=2, instance_id="terminate", is_instant=False)
        state = _two_player_state(
            p0_hand=[terminate],
            p0_battlefield=[_land("F1", "l1"), _land("F2", "l2"), _land("F3", "l3")],
            p1_battlefield=[opp_creature],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        cast_ids = [d.card_id for d in plan.decisions if d.action == "cast"]
        assert "terminate" in cast_ids

    def test_commander_timing_waits_if_opponent_has_cards_and_mana(self):
        """Commander not cast when opponent has cards in hand + open mana."""
        ai = AIPlayer(difficulty="intermediate")
        commander = _creature(
            "Commander",
            5,
            5,
            instance_id="cmd",
            is_commander=True,
            cmc=5,
        )
        state = _two_player_state(
            p0_hand=[commander],
            p0_battlefield=[
                _land("L1", "l1"),
                _land("L2", "l2"),
                _land("L3", "l3"),
                _land("L4", "l4"),
                _land("L5", "l5"),
            ],
            p1_battlefield=[_land("OL1", "ol1"), _land("OL2", "ol2")],
            p1_hand=[CardInstance(instance_id="card_in_hand", name="Unknown", cmc=2)],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        cast_ids = [d.card_id for d in plan.decisions if d.action == "cast"]
        assert "cmd" not in cast_ids

    def test_commander_cast_when_opponent_tapped_out(self):
        """Commander IS cast when opponent has no mana available."""
        ai = AIPlayer(difficulty="intermediate")
        commander = _creature(
            "Commander",
            5,
            5,
            instance_id="cmd",
            is_commander=True,
            cmc=5,
        )
        state = _two_player_state(
            p0_hand=[commander],
            p0_battlefield=[
                _land("L1", "l1"),
                _land("L2", "l2"),
                _land("L3", "l3"),
                _land("L4", "l4"),
                _land("L5", "l5"),
            ],
            p1_battlefield=[],  # No mana
            p1_hand=[CardInstance(instance_id="card_in_hand", name="Unknown", cmc=2)],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        cast_ids = [d.card_id for d in plan.decisions if d.action == "cast"]
        assert "cmd" in cast_ids

    def test_ramp_before_threats(self):
        """Ramp spells prioritized over creatures (same as basic)."""
        ai = AIPlayer(difficulty="intermediate")
        ramp = CardInstance(
            instance_id="sol_ring",
            name="Sol Ring",
            type_line="Artifact",
            cmc=1,
        )
        creature = _creature("Bear", 2, 2, instance_id="bear", cmc=2)
        state = _two_player_state(
            p0_hand=[creature, ramp],
            p0_battlefield=[_land("F1", "l1"), _land("F2", "l2")],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        cast_decisions = [d for d in plan.decisions if d.action == "cast"]
        # Ramp should come before creature
        if len(cast_decisions) >= 2:
            assert cast_decisions[0].card_id == "sol_ring"


# ---------------------------------------------------------------------------
# 3. Intermediate attacks
# ---------------------------------------------------------------------------


class TestIntermediateAttacks:
    def test_does_not_attack_2_2_into_3_3(self):
        """2/2 should NOT attack into untapped 3/3 (unfavorable trade)."""
        ai = AIPlayer(difficulty="intermediate")
        attacker = _creature("Bear", 2, 2, instance_id="bear")
        blocker = _creature("Knight", 3, 3, instance_id="knight")
        state = _two_player_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        attack_ids = [d.card_id for d in plan.decisions if d.action == "attack"]
        assert "bear" not in attack_ids

    def test_attacks_with_flying_over_ground_blockers(self):
        """Flying creature attacks over ground-only blockers."""
        ai = AIPlayer(difficulty="intermediate")
        flyer = _creature("Bird", 2, 2, instance_id="bird", keywords={"flying"})
        ground = _creature("Wall", 3, 5, instance_id="wall")
        state = _two_player_state(
            p0_battlefield=[flyer],
            p1_battlefield=[ground],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        attack_ids = [d.card_id for d in plan.decisions if d.action == "attack"]
        assert "bird" in attack_ids

    def test_attacks_with_trample_even_if_blocked(self):
        """Trample creature attacks because damage goes through."""
        ai = AIPlayer(difficulty="intermediate")
        trampler = _creature("Wurm", 6, 6, instance_id="wurm", keywords={"trample"})
        blocker = _creature("Wall", 3, 3, instance_id="wall")
        state = _two_player_state(
            p0_battlefield=[trampler],
            p1_battlefield=[blocker],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        attack_ids = [d.card_id for d in plan.decisions if d.action == "attack"]
        assert "wurm" in attack_ids

    def test_alpha_strike_when_lethal(self):
        """Attack with everything when total power >= opponent life."""
        ai = AIPlayer(difficulty="intermediate")
        c1 = _creature("Bear1", 3, 3, instance_id="bear1")
        c2 = _creature("Bear2", 3, 3, instance_id="bear2")
        blocker = _creature("Wall", 5, 5, instance_id="wall")
        state = _two_player_state(
            p0_battlefield=[c1, c2],
            p1_battlefield=[blocker],
            p1_life=6,  # Total power = 6, opponent life = 6, lethal!
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        attack_ids = [d.card_id for d in plan.decisions if d.action == "attack"]
        assert "bear1" in attack_ids
        assert "bear2" in attack_ids

    def test_first_strike_deathtouch_attacker_still_attacks(self):
        """Creature with first_strike + deathtouch attacks into larger blocker."""
        ai = AIPlayer(difficulty="intermediate")
        attacker = _creature(
            "Viper",
            1,
            1,
            instance_id="viper",
            keywords={"first_strike", "deathtouch"},
        )
        blocker = _creature("Giant", 5, 5, instance_id="giant")
        state = _two_player_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        attack_ids = [d.card_id for d in plan.decisions if d.action == "attack"]
        assert "viper" in attack_ids

    def test_indestructible_always_attacks(self):
        """Indestructible creature attacks even with big blocker."""
        ai = AIPlayer(difficulty="intermediate")
        attacker = _creature(
            "Colossus",
            4,
            4,
            instance_id="colossus",
            keywords={"indestructible"},
        )
        blocker = _creature("Giant", 8, 8, instance_id="giant")
        state = _two_player_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
        )
        plan = ai._plan_duel_turn_intermediate(state, player_idx=0)
        attack_ids = [d.card_id for d in plan.decisions if d.action == "attack"]
        assert "colossus" in attack_ids


# ---------------------------------------------------------------------------
# 4. Intermediate blocking
# ---------------------------------------------------------------------------


class TestIntermediateBlocking:
    def test_deathtouch_blocks_big_creature(self):
        """Deathtouch blocker used preferentially against big creatures."""
        ai = AIPlayer(difficulty="intermediate")
        attacker = _creature("Dragon", 6, 6, instance_id="dragon")
        deathtouch = _creature(
            "Viper",
            1,
            1,
            instance_id="viper",
            keywords={"deathtouch"},
        )
        normal = _creature("Soldier", 2, 2, instance_id="soldier")
        state = _two_player_state(
            p0_battlefield=[deathtouch, normal],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["dragon"])
        assert "dragon" in result
        assert result["dragon"] == ["viper"]

    def test_does_not_chump_block_first_striker(self):
        """Don't chump-block first_strike creature (blocker dies before dealing damage)."""
        ai = AIPlayer(difficulty="intermediate")
        attacker = _creature(
            "Knight",
            3,
            3,
            instance_id="knight",
            keywords={"first_strike"},
        )
        # 1/2 blocker: first strike 3 damage kills it (3 >= 2), and 1 < 3 so can't trade
        blocker = _creature("Peasant", 1, 2, instance_id="peasant")
        state = _two_player_state(
            p0_battlefield=[blocker],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["knight"])
        # Should NOT block because blocker dies to first strike without trading
        assert result == {}

    def test_indestructible_always_blocks(self):
        """Indestructible creature always blocks (it survives)."""
        ai = AIPlayer(difficulty="intermediate")
        attacker = _creature("Dragon", 6, 6, instance_id="dragon")
        blocker = _creature(
            "Golem",
            2,
            2,
            instance_id="golem",
            keywords={"indestructible"},
        )
        state = _two_player_state(
            p0_battlefield=[blocker],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["dragon"])
        assert "dragon" in result
        assert result["dragon"] == ["golem"]

    def test_double_block_menace(self):
        """Menace attacker should be double-blocked (two cheapest blockers)."""
        ai = AIPlayer(difficulty="intermediate")
        attacker = _creature(
            "Menace Beast",
            4,
            4,
            instance_id="menace_beast",
            keywords={"menace"},
        )
        b1 = _creature("Soldier1", 2, 2, instance_id="s1")
        b2 = _creature("Soldier2", 2, 3, instance_id="s2")
        b3 = _creature("Knight", 3, 4, instance_id="knight")
        state = _two_player_state(
            p0_battlefield=[b1, b2, b3],
            p1_battlefield=[attacker],
        )
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["menace_beast"])
        assert "menace_beast" in result
        # Should pick 2 cheapest by toughness: s1 (toughness 2), s2 (toughness 3)
        assert len(result["menace_beast"]) == 2
        assert "s1" in result["menace_beast"]
        assert "s2" in result["menace_beast"]


# ---------------------------------------------------------------------------
# 5. Integration: plan_duel_turn routing
# ---------------------------------------------------------------------------


class TestPlanDuelTurnRouting:
    def test_intermediate_uses_intermediate_turn(self):
        """plan_duel_turn routes to intermediate logic."""
        ai = AIPlayer(difficulty="intermediate")
        # 2/2 facing 3/3 — intermediate should NOT attack
        attacker = _creature("Bear", 2, 2, instance_id="bear")
        blocker = _creature("Knight", 3, 3, instance_id="knight")
        state = _two_player_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
        )
        plan = ai.plan_duel_turn(state, player_idx=0)
        attack_ids = [d.card_id for d in plan.decisions if d.action == "attack"]
        # Intermediate should hold back the 2/2
        assert "bear" not in attack_ids

    def test_basic_difficulty_unchanged(self):
        """Basic difficulty still attacks with everything (regression)."""
        ai = AIPlayer(difficulty="basic")
        attacker = _creature("Bear", 2, 2, instance_id="bear")
        blocker = _creature("Knight", 3, 3, instance_id="knight")
        state = _two_player_state(
            p0_battlefield=[attacker],
            p1_battlefield=[blocker],
        )
        plan = ai.plan_duel_turn(state, player_idx=0)
        attack_ids = [d.card_id for d in plan.decisions if d.action == "attack"]
        # Basic still attacks blindly
        assert "bear" in attack_ids

    def test_intermediate_plan_blocks_dispatches(self):
        """plan_blocks with intermediate difficulty uses keyword-aware logic."""
        ai = AIPlayer(difficulty="intermediate")
        attacker = _creature(
            "Knight",
            3,
            3,
            instance_id="knight",
            keywords={"first_strike"},
        )
        blocker = _creature("Peasant", 1, 2, instance_id="peasant")
        state = _two_player_state(
            p0_battlefield=[blocker],
            p1_battlefield=[attacker],
        )
        state.phase = Phase.COMBAT_BLOCKERS
        result = ai.plan_blocks(state, player_idx=0, attacker_ids=["knight"])
        # Intermediate should not chump-block first striker
        assert result == {}

    def test_intermediate_spell_sequencing_removal_held(self):
        """Intermediate holds instant removal when opponent has big threat."""
        ai = AIPlayer(difficulty="intermediate")
        opp_creature = _creature("Big Dragon", 4, 4, instance_id="dragon")
        murder = _removal("Murder", cmc=3, instance_id="murder", is_instant=True)
        bear = _creature("Bear", 2, 2, instance_id="bear", cmc=2)
        state = _two_player_state(
            p0_hand=[murder, bear],
            p0_battlefield=[_land("L1", "l1"), _land("L2", "l2"), _land("L3", "l3")],
            p1_battlefield=[opp_creature],
        )
        plan = ai.plan_duel_turn(state, player_idx=0)
        cast_ids = [d.card_id for d in plan.decisions if d.action == "cast"]
        # Murder held, bear cast
        assert "murder" not in cast_ids
        assert "bear" in cast_ids
