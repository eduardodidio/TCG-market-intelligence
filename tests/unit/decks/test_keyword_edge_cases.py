"""Edge case tests for keyword interactions in the duel engine."""

from __future__ import annotations

import random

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
    declare_attackers(duel, attacker_ids)
    declare_blockers(duel, blocker_assignments or {})
    resolve_combat(duel)
    return duel


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


class TestZeroPowerDeathtouch:
    def test_zero_power_deathtouch_does_not_kill(self):
        """0-power creature with deathtouch deals 0 damage — not lethal (requires >0)."""
        duel = _duel()
        dt = _place(duel, 0, "Viper", 0, 1, {"deathtouch"})
        big = _place(duel, 1, "Giant", 5, 5)

        _run_combat(duel, [dt.instance_id], {dt.instance_id: [big.instance_id]})

        # 0 damage is NOT lethal even with deathtouch (_is_lethal returns False for damage<=0)
        assert any(c.instance_id == big.instance_id for c in duel.game.players[1].battlefield)
        # Viper dies from 5 damage
        assert any(c.instance_id == dt.instance_id for c in duel.game.players[0].graveyard)

    def test_zero_power_deathtouch_no_player_damage_unblocked(self):
        """0-power deathtouch creature deals 0 damage to player when unblocked."""
        duel = _duel()
        dt = _place(duel, 0, "Toxic Frog", 0, 3, {"deathtouch"})

        _run_combat(duel, [dt.instance_id])

        assert duel.game.players[1].life == 40  # No damage dealt


class TestManyKeywords:
    def test_creature_with_five_keywords(self):
        """Creature with 5+ keywords: all abilities function correctly."""
        duel = _duel()
        # Flying + vigilance + lifelink + trample + first_strike
        super_creature = _place(
            duel,
            0,
            "Mythic Angel",
            5,
            5,
            {"flying", "vigilance", "lifelink", "trample", "first_strike"},
        )
        blocker = _place(duel, 1, "Guard", 2, 2, {"flying"})  # Can block flyer

        declare_attackers(duel, [super_creature.instance_id])
        # Vigilance: not tapped
        assert not super_creature.tapped

        declare_blockers(duel, {super_creature.instance_id: [blocker.instance_id]})
        resolve_combat(duel)

        # First strike kills blocker (5>=2) before blocker hits back
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].graveyard)
        # Angel survives
        assert any(
            c.instance_id == super_creature.instance_id for c in duel.game.players[0].battlefield
        )
        # Trample: 5 power - 2 toughness = 3 to player
        assert duel.game.players[1].life == 40 - 3
        # Lifelink: gains life for all damage (2 to blocker + 3 trample = 5)
        assert duel.game.players[0].life == 40 + 5


class TestIndestructibleCommanderDamage:
    def test_indestructible_commander_still_tracks_commander_damage(self):
        """Indestructible creature survives, but commander damage accumulates."""
        duel = _duel()
        cmd = _place(duel, 0, "Indestructo", 7, 7, {"indestructible"}, is_commander=True)

        _run_combat(duel, [cmd.instance_id])

        # Commander damage tracked on defender
        assert duel.game.players[1].commander_damage.get("Indestructo", 0) == 7
        assert duel.game.players[1].life == 40 - 7

    def test_indestructible_commander_damage_accumulates_over_turns(self):
        """Commander damage from indestructible commander accumulates across turns."""
        duel = _duel()
        cmd = _place(duel, 0, "Indestructo", 7, 7, {"indestructible"}, is_commander=True)

        # Turn 1: attack
        _run_combat(duel, [cmd.instance_id])
        assert duel.game.players[1].commander_damage.get("Indestructo", 0) == 7

        # Advance turns (back to player 0)
        from src.decks.duel_engine import advance_turn

        advance_turn(duel)
        advance_turn(duel)

        # Turn 3: attack again
        _run_combat(duel, [cmd.instance_id])
        assert duel.game.players[1].commander_damage.get("Indestructo", 0) == 14


class TestDoubleStrikeTrample:
    def test_double_strike_trample_excess_in_both_phases(self):
        """Double strike + trample: excess damage tramples in first-strike AND regular phase."""
        duel = _duel()
        ds_trample = _place(duel, 0, "Champion", 6, 6, {"double_strike", "trample"})
        blocker = _place(duel, 1, "Wall", 1, 3)

        _run_combat(
            duel,
            [ds_trample.instance_id],
            {ds_trample.instance_id: [blocker.instance_id]},
        )

        # FS phase: 6 power, blocker toughness 3 -> 3 to blocker (lethal), 3 tramples
        # Blocker dies in FS phase
        # Regular phase: blocker dead, all 6 damage goes to player
        # Total trample: 3 + 6 = 9
        assert duel.game.players[1].life == 40 - 9
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].graveyard)


class TestLifelinkFirstStrikeDeath:
    def test_lifelink_creature_gains_life_from_first_strike_even_if_killed_in_regular(self):
        """Lifelink + first_strike: creature gains life in FS phase, then dies in regular phase."""
        duel = _duel()
        # 2/1 with lifelink + first_strike vs 3/4
        ll_fs = _place(duel, 0, "Healer", 2, 1, {"lifelink", "first_strike"})
        big = _place(duel, 1, "Giant", 3, 4)

        _run_combat(duel, [ll_fs.instance_id], {ll_fs.instance_id: [big.instance_id]})

        # FS phase: 2 damage to Giant (2<4, Giant survives). Controller gains 2 life.
        # Regular: Giant hits back with 3 (3>=1, Healer dies).
        assert duel.game.players[0].life == 40 + 2  # Gained life from FS phase
        assert any(c.instance_id == ll_fs.instance_id for c in duel.game.players[0].graveyard)
        assert any(c.instance_id == big.instance_id for c in duel.game.players[1].battlefield)

    def test_lifelink_first_strike_kills_blocker_full_heal(self):
        """Lifelink + first_strike creature kills blocker in FS and gains life, survives."""
        duel = _duel()
        ll_fs = _place(duel, 0, "Paladin", 3, 3, {"lifelink", "first_strike"})
        blocker = _place(duel, 1, "Guard", 4, 3)

        _run_combat(duel, [ll_fs.instance_id], {ll_fs.instance_id: [blocker.instance_id]})

        # FS phase: 3 damage to Guard (3>=3, Guard dies). Controller gains 3 life.
        # Regular: Guard already dead, no damage back.
        assert duel.game.players[0].life == 40 + 3
        assert any(c.instance_id == blocker.instance_id for c in duel.game.players[1].graveyard)
        assert any(c.instance_id == ll_fs.instance_id for c in duel.game.players[0].battlefield)


class TestNoKeywordsRegression:
    def test_vanilla_creature_no_keywords_field(self):
        """Creature with empty keywords set behaves identically to original v1 logic."""
        duel = _duel()
        atk = _place(duel, 0, "Bear", 2, 2, set())
        blk = _place(duel, 1, "Bear2", 2, 2, set())

        _run_combat(duel, [atk.instance_id], {atk.instance_id: [blk.instance_id]})

        assert any(c.instance_id == atk.instance_id for c in duel.game.players[0].graveyard)
        assert any(c.instance_id == blk.instance_id for c in duel.game.players[1].graveyard)
        assert duel.game.players[1].life == 40
