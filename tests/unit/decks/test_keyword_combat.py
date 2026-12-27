"""Tests for keyword-aware combat resolution in the duel engine."""

from __future__ import annotations

import random

import pytest

from src.decks.duel_engine import (
    DuelState,
    declare_attackers,
    declare_blockers,
    initialize_duel,
    resolve_combat,
)
from src.decks.game_state import CardInstance

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_deck(n: int = 30, prefix: str = "Card") -> list[dict]:
    cards: list[dict] = []
    for i in range(n):
        if i < n // 3:
            cards.append(
                {
                    "name": f"{prefix} Land {i}",
                    "type_line": "Basic Land — Forest",
                    "quantity": 1,
                }
            )
        else:
            cards.append(
                {
                    "name": f"{prefix} Creature {i}",
                    "type_line": "Creature — Beast",
                    "mana_cost": "{2}{G}",
                    "power": "3",
                    "toughness": "3",
                    "quantity": 1,
                }
            )
    return cards


def _duel() -> DuelState:
    return initialize_duel(_make_deck(), _make_deck(), rng=random.Random(42))


def _place(
    state: DuelState,
    player_idx: int,
    name: str = "Creature",
    power: int = 3,
    toughness: int = 3,
    keywords: set[str] | None = None,
    is_commander: bool = False,
) -> CardInstance:
    card = CardInstance(
        name=name,
        type_line="Creature — Beast",
        power=str(power),
        toughness=str(toughness),
        keywords=keywords or set(),
        is_commander=is_commander,
    )
    state.game.players[player_idx].battlefield.append(card)
    return card


def _run_combat(
    duel: DuelState,
    attacker_ids: list[str],
    blocker_assignments: dict[str, list[str]] | None = None,
) -> DuelState:
    """Shortcut to run full combat sequence."""
    declare_attackers(duel, attacker_ids)
    declare_blockers(duel, blocker_assignments or {})
    resolve_combat(duel)
    return duel


# ---------------------------------------------------------------------------
# Flying
# ---------------------------------------------------------------------------


class TestFlying:
    def test_ground_blocker_cannot_block_flyer(self):
        duel = _duel()
        flyer = _place(duel, 0, "Eagle", 2, 2, {"flying"})
        ground = _place(duel, 1, "Bear", 2, 2)

        declare_attackers(duel, [flyer.instance_id])
        with pytest.raises(ValueError, match="cannot block flying"):
            declare_blockers(duel, {flyer.instance_id: [ground.instance_id]})

    def test_flying_blocker_can_block_flyer(self):
        duel = _duel()
        flyer_atk = _place(duel, 0, "Eagle", 2, 2, {"flying"})
        flyer_blk = _place(duel, 1, "Hawk", 2, 2, {"flying"})

        declare_attackers(duel, [flyer_atk.instance_id])
        declare_blockers(duel, {flyer_atk.instance_id: [flyer_blk.instance_id]})
        resolve_combat(duel)

        # Both die in mutual destruction
        assert any(c.instance_id == flyer_atk.instance_id for c in duel.game.players[0].graveyard)
        assert any(c.instance_id == flyer_blk.instance_id for c in duel.game.players[1].graveyard)

    def test_reach_blocker_can_block_flyer(self):
        duel = _duel()
        flyer = _place(duel, 0, "Eagle", 2, 2, {"flying"})
        reach = _place(duel, 1, "Spider", 2, 4, {"reach"})

        declare_attackers(duel, [flyer.instance_id])
        declare_blockers(duel, {flyer.instance_id: [reach.instance_id]})
        resolve_combat(duel)

        # Flyer dies (2 power >= 2 toughness from reach's 2 power)
        assert any(c.instance_id == flyer.instance_id for c in duel.game.players[0].graveyard)
        # Reach survives (2 power < 4 toughness)
        assert any(c.instance_id == reach.instance_id for c in duel.game.players[1].battlefield)


# ---------------------------------------------------------------------------
# Trample
# ---------------------------------------------------------------------------


class TestTrample:
    def test_excess_damage_to_player(self):
        duel = _duel()
        trampler = _place(duel, 0, "Rhino", 5, 5, {"trample"})
        blocker = _place(duel, 1, "Bear", 2, 2)

        _run_combat(duel, [trampler.instance_id], {trampler.instance_id: [blocker.instance_id]})

        # 5 power - 2 toughness = 3 trample damage
        assert duel.game.players[1].life == 40 - 3
        # Blocker dies
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].graveyard)

    def test_no_trample_no_excess(self):
        """Without trample, blocked creature deals no damage to player."""
        duel = _duel()
        big = _place(duel, 0, "Giant", 5, 5)
        small = _place(duel, 1, "Squirrel", 1, 1)

        _run_combat(duel, [big.instance_id], {big.instance_id: [small.instance_id]})

        assert duel.game.players[1].life == 40  # No damage to player


# ---------------------------------------------------------------------------
# First Strike
# ---------------------------------------------------------------------------


class TestFirstStrike:
    def test_first_strike_kills_before_regular_damage(self):
        """3/1 first_strike vs 2/3: kills blocker before getting hit."""
        duel = _duel()
        fs = _place(duel, 0, "Warrior", 3, 1, {"first_strike"})
        blocker = _place(duel, 1, "Guard", 2, 3)

        _run_combat(duel, [fs.instance_id], {fs.instance_id: [blocker.instance_id]})

        # First striker deals 3 damage to blocker (3 >= 3 toughness -> dies in FS phase)
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].graveyard)
        # First striker survives (blocker died before dealing regular damage)
        assert any(c.instance_id == fs.instance_id for c in duel.game.players[0].battlefield)

    def test_first_strike_does_not_save_if_cant_kill(self):
        """2/1 first_strike vs 3/4: first striker can't kill blocker, blocker hits back."""
        duel = _duel()
        fs = _place(duel, 0, "Scout", 2, 1, {"first_strike"})
        blocker = _place(duel, 1, "Wall", 3, 4)

        _run_combat(duel, [fs.instance_id], {fs.instance_id: [blocker.instance_id]})

        # First striker deals 2 to blocker (2 < 4 toughness -> survives)
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].battlefield)
        # Blocker deals 3 to first striker (3 >= 1 toughness -> dies)
        assert any(c.instance_id == fs.instance_id for c in duel.game.players[0].graveyard)


# ---------------------------------------------------------------------------
# Double Strike
# ---------------------------------------------------------------------------


class TestDoubleStrike:
    def test_double_strike_unblocked_deals_twice(self):
        duel = _duel()
        ds = _place(duel, 0, "Champion", 4, 4, {"double_strike"})

        _run_combat(duel, [ds.instance_id])

        # 4 damage in first-strike phase + 4 in regular = 8 total
        assert duel.game.players[1].life == 40 - 8

    def test_double_strike_blocked_deals_in_both_phases(self):
        """4/4 double_strike vs 3/5: deals 4 in FS phase (blocker survives at 5 tough),
        then 4 in regular = 8 total to blocker (8 >= 5 -> dies).
        Blocker hits back once in regular = 3 to attacker."""
        duel = _duel()
        ds = _place(duel, 0, "Champion", 4, 4, {"double_strike"})
        blocker = _place(duel, 1, "Wall", 3, 5)

        _run_combat(duel, [ds.instance_id], {ds.instance_id: [blocker.instance_id]})

        # FS phase: 4 to blocker (4<5 survives). Regular: 4 again (4<5).
        # Blocker hits back: 3<4. Both survive.
        assert any(c.instance_id == ds.instance_id for c in duel.game.players[0].battlefield)
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].battlefield)
        assert duel.game.players[1].life == 40  # Blocked, no player damage


# ---------------------------------------------------------------------------
# Deathtouch
# ---------------------------------------------------------------------------


class TestDeathtouch:
    def test_deathtouch_kills_big_creature(self):
        duel = _duel()
        dt = _place(duel, 0, "Viper", 1, 1, {"deathtouch"})
        big = _place(duel, 1, "Giant", 10, 10)

        _run_combat(duel, [dt.instance_id], {dt.instance_id: [big.instance_id]})

        # 1 damage from deathtouch = lethal to 10/10
        assert any(c.instance_id == big.instance_id for c in duel.game.players[1].graveyard)
        # Viper dies too (10 >= 1)
        assert any(c.instance_id == dt.instance_id for c in duel.game.players[0].graveyard)

    def test_deathtouch_vs_indestructible(self):
        """Deathtouch does NOT destroy indestructible creatures."""
        duel = _duel()
        dt = _place(duel, 0, "Viper", 1, 1, {"deathtouch"})
        indestr = _place(duel, 1, "Titan", 5, 5, {"indestructible"})

        _run_combat(duel, [dt.instance_id], {dt.instance_id: [indestr.instance_id]})

        # Indestructible creature survives
        assert any(c.instance_id == indestr.instance_id for c in duel.game.players[1].battlefield)
        # Viper dies (5 >= 1)
        assert any(c.instance_id == dt.instance_id for c in duel.game.players[0].graveyard)


# ---------------------------------------------------------------------------
# Lifelink
# ---------------------------------------------------------------------------


class TestLifelink:
    def test_lifelink_unblocked_heals_controller(self):
        duel = _duel()
        ll = _place(duel, 0, "Angel", 3, 3, {"lifelink"})

        _run_combat(duel, [ll.instance_id])

        assert duel.game.players[1].life == 40 - 3
        assert duel.game.players[0].life == 40 + 3  # Gained 3 life

    def test_lifelink_blocked_heals_from_blocker_damage(self):
        duel = _duel()
        ll = _place(duel, 0, "Angel", 3, 3, {"lifelink"})
        blocker = _place(duel, 1, "Bear", 2, 2)

        _run_combat(duel, [ll.instance_id], {ll.instance_id: [blocker.instance_id]})

        # lethal_amount = 2 (toughness). damage_to_blocker = min(3,2) = 2.
        # No trample, so excess lost. total_lifelink = 2.
        assert duel.game.players[0].life == 40 + 2


# ---------------------------------------------------------------------------
# Vigilance
# ---------------------------------------------------------------------------


class TestVigilance:
    def test_vigilance_does_not_tap(self):
        duel = _duel()
        vig = _place(duel, 0, "Knight", 3, 3, {"vigilance"})

        declare_attackers(duel, [vig.instance_id])

        assert not vig.tapped  # Vigilance: doesn't tap

    def test_normal_creature_taps_when_attacking(self):
        """Control: normal creature taps."""
        duel = _duel()
        normal = _place(duel, 0, "Bear", 2, 2)

        declare_attackers(duel, [normal.instance_id])

        assert normal.tapped


# ---------------------------------------------------------------------------
# Menace
# ---------------------------------------------------------------------------


class TestMenace:
    def test_menace_rejects_single_blocker(self):
        duel = _duel()
        menace = _place(duel, 0, "Rogue", 3, 3, {"menace"})
        blocker = _place(duel, 1, "Guard", 2, 2)

        declare_attackers(duel, [menace.instance_id])
        with pytest.raises(ValueError, match="menace"):
            declare_blockers(duel, {menace.instance_id: [blocker.instance_id]})

    def test_menace_accepts_two_blockers(self):
        duel = _duel()
        menace = _place(duel, 0, "Rogue", 3, 3, {"menace"})
        b1 = _place(duel, 1, "Guard1", 1, 1)
        b2 = _place(duel, 1, "Guard2", 1, 1)

        declare_attackers(duel, [menace.instance_id])
        declare_blockers(duel, {menace.instance_id: [b1.instance_id, b2.instance_id]})
        resolve_combat(duel)

        # Both blockers should die (3 power assigns lethal to each: 1 to first, 1 to second)
        assert any(c.instance_id == b1.instance_id for c in duel.game.players[1].graveyard)
        assert any(c.instance_id == b2.instance_id for c in duel.game.players[1].graveyard)

    def test_menace_unblocked_deals_damage(self):
        """Menace creature not blocked at all deals damage normally."""
        duel = _duel()
        menace = _place(duel, 0, "Rogue", 3, 3, {"menace"})

        _run_combat(duel, [menace.instance_id])

        assert duel.game.players[1].life == 40 - 3


# ---------------------------------------------------------------------------
# Indestructible
# ---------------------------------------------------------------------------


class TestIndestructible:
    def test_indestructible_survives_lethal_damage(self):
        duel = _duel()
        indestr = _place(duel, 0, "Colossus", 3, 3, {"indestructible"})
        blocker = _place(duel, 1, "Giant", 5, 5)

        _run_combat(duel, [indestr.instance_id], {indestr.instance_id: [blocker.instance_id]})

        # Indestructible survives even though 5 >= 3
        assert any(c.instance_id == indestr.instance_id for c in duel.game.players[0].battlefield)
        # Giant survives (3 < 5)
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].battlefield)


# ---------------------------------------------------------------------------
# Keyword combinations
# ---------------------------------------------------------------------------


class TestKeywordCombinations:
    def test_trample_plus_deathtouch(self):
        """Deathtouch+trample: 1 damage to blocker is lethal, rest tramples."""
        duel = _duel()
        dt_trample = _place(duel, 0, "Horror", 5, 5, {"deathtouch", "trample"})
        blocker = _place(duel, 1, "Wall", 0, 7)

        _run_combat(
            duel,
            [dt_trample.instance_id],
            {dt_trample.instance_id: [blocker.instance_id]},
        )

        # With deathtouch, only 1 damage needed for blocker. Remaining 4 tramples.
        assert duel.game.players[1].life == 40 - 4
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].graveyard)

    def test_first_strike_plus_deathtouch(self):
        """First strike + deathtouch: kills blocker before it deals damage."""
        duel = _duel()
        fs_dt = _place(duel, 0, "Assassin", 1, 1, {"first_strike", "deathtouch"})
        blocker = _place(duel, 1, "Giant", 5, 5)

        _run_combat(duel, [fs_dt.instance_id], {fs_dt.instance_id: [blocker.instance_id]})

        # First strike phase: 1 damage with deathtouch kills the 5/5
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].graveyard)
        # Assassin survives (blocker died in FS phase, can't hit back)
        assert any(c.instance_id == fs_dt.instance_id for c in duel.game.players[0].battlefield)

    def test_lifelink_plus_trample(self):
        """Lifelink + trample: gain life from blocker damage AND trample damage."""
        duel = _duel()
        lt = _place(duel, 0, "Wurm", 6, 6, {"lifelink", "trample"})
        blocker = _place(duel, 1, "Bear", 2, 2)

        _run_combat(duel, [lt.instance_id], {lt.instance_id: [blocker.instance_id]})

        # 2 damage to blocker (lethal), 4 tramples to player
        assert duel.game.players[1].life == 40 - 4
        # Lifelink: gains life for all damage dealt (2 to blocker + 4 trample = 6)
        assert duel.game.players[0].life == 40 + 6

    def test_multiple_keywords_on_same_creature(self):
        """Creature with flying, vigilance, lifelink: all work together."""
        duel = _duel()
        angel = _place(duel, 0, "Angel", 4, 4, {"flying", "vigilance", "lifelink"})

        declare_attackers(duel, [angel.instance_id])
        assert not angel.tapped  # Vigilance

        declare_blockers(duel, {})
        resolve_combat(duel)

        assert duel.game.players[1].life == 40 - 4
        assert duel.game.players[0].life == 40 + 4  # Lifelink

    def test_no_keywords_original_behavior(self):
        """Creatures without keywords behave like original v1."""
        duel = _duel()
        atk = _place(duel, 0, "Bear", 3, 3)
        blk = _place(duel, 1, "Bear2", 3, 3)

        _run_combat(duel, [atk.instance_id], {atk.instance_id: [blk.instance_id]})

        # Mutual destruction
        assert any(c.instance_id == atk.instance_id for c in duel.game.players[0].graveyard)
        assert any(c.instance_id == blk.instance_id for c in duel.game.players[1].graveyard)
        assert duel.game.players[1].life == 40

    def test_commander_with_trample_tracks_commander_damage(self):
        """Commander with trample: excess damage tracked as commander damage."""
        duel = _duel()
        cmd = _place(duel, 0, "Dragon", 7, 7, {"trample"}, is_commander=True)
        blocker = _place(duel, 1, "Guard", 2, 2)

        _run_combat(duel, [cmd.instance_id], {cmd.instance_id: [blocker.instance_id]})

        # 7 power - 2 toughness = 5 trample damage
        assert duel.game.players[1].life == 40 - 5
        assert duel.game.players[1].commander_damage.get("Dragon", 0) == 5

    def test_double_strike_plus_trample(self):
        """Double strike + trample: trample damage in both phases."""
        duel = _duel()
        ds_trample = _place(duel, 0, "Champion", 5, 5, {"double_strike", "trample"})
        blocker = _place(duel, 1, "Bear", 2, 2)

        _run_combat(
            duel,
            [ds_trample.instance_id],
            {ds_trample.instance_id: [blocker.instance_id]},
        )

        # FS phase: 5 power, blocker toughness 2 -> 2 to blocker (lethal), 3 tramples
        # Blocker dies in FS phase
        # Regular phase: blocker is dead, all 5 damage goes to player
        # Total player damage: 3 + 5 = 8
        assert duel.game.players[1].life == 40 - 8
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].graveyard)

    def test_multiple_blockers_damage_distribution(self):
        """Attacker distributes damage across multiple blockers in order."""
        duel = _duel()
        big = _place(duel, 0, "Giant", 6, 6, {"trample"})
        b1 = _place(duel, 1, "Guard1", 1, 2)
        b2 = _place(duel, 1, "Guard2", 1, 2)

        _run_combat(
            duel,
            [big.instance_id],
            {big.instance_id: [b1.instance_id, b2.instance_id]},
        )

        # 6 power: 2 to first blocker (lethal), 2 to second (lethal), 2 tramples
        assert any(c.instance_id == b1.instance_id for c in duel.game.players[1].graveyard)
        assert any(c.instance_id == b2.instance_id for c in duel.game.players[1].graveyard)
        assert duel.game.players[1].life == 40 - 2
