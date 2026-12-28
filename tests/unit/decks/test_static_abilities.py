"""Tests for static ability parser and buff calculator."""

from __future__ import annotations

from src.decks.game_state import CardInstance
from src.decks.static_abilities import (
    StaticAbilityDef,
    StaticAbilityType,
    calculate_static_buffs,
    parse_static_abilities,
)

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _creature(
    name: str,
    type_line: str = "Creature",
    power: str = "2",
    toughness: str = "2",
    static_abilities: list | None = None,
) -> CardInstance:
    ci = CardInstance(name=name, type_line=type_line, power=power, toughness=toughness)
    if static_abilities:
        ci.static_abilities = static_abilities
    return ci


# ---------------------------------------------------------------------------
# parse_static_abilities — anthem / lord / keyword grant
# ---------------------------------------------------------------------------


class TestParseStaticAbilitiesAnthem:
    def test_other_creatures_anthem(self):
        result = parse_static_abilities("Other creatures you control get +1/+1")
        assert len(result) == 1
        sa = result[0]
        assert sa.ability_type == StaticAbilityType.ANTHEM
        assert sa.power_mod == 1
        assert sa.toughness_mod == 1
        assert sa.affects_self is False

    def test_self_including_anthem(self):
        result = parse_static_abilities("Creatures you control get +1/+0")
        assert len(result) == 1
        sa = result[0]
        # When no "Other" prefix, the SELF_ANTHEM pattern matches
        # but since _SELF_ANTHEM_RE only fires when no "Other" matched,
        # ability_type is ANTHEM with affects_self=True
        assert sa.ability_type == StaticAbilityType.ANTHEM
        assert sa.power_mod == 1
        assert sa.toughness_mod == 0
        assert sa.affects_self is True


class TestParseStaticAbilitiesLord:
    def test_zombie_lord(self):
        result = parse_static_abilities("Other Zombie creatures you control get +1/+1")
        assert len(result) == 1
        sa = result[0]
        assert sa.ability_type == StaticAbilityType.LORD
        assert sa.creature_type_filter == "Zombie"
        assert sa.power_mod == 1
        assert sa.toughness_mod == 1
        assert sa.affects_self is False


class TestParseStaticAbilitiesKeywordGrant:
    def test_other_creatures_have_flying(self):
        result = parse_static_abilities("Other creatures you control have flying.")
        kw_grants = [s for s in result if s.ability_type == StaticAbilityType.KEYWORD_GRANT]
        assert len(kw_grants) == 1
        assert kw_grants[0].granted_keyword == "flying"
        assert kw_grants[0].affects_self is False


class TestParseStaticAbilitiesEdgeCases:
    def test_no_static_text(self):
        result = parse_static_abilities("Flying, trample")
        assert result == []

    def test_none_input(self):
        result = parse_static_abilities(None)
        assert result == []

    def test_empty_string(self):
        result = parse_static_abilities("")
        assert result == []


# ---------------------------------------------------------------------------
# calculate_static_buffs
# ---------------------------------------------------------------------------


class TestCalculateStaticBuffs:
    def test_lord_buffs_matching_creatures(self):
        lord = _creature(
            "Death Baron",
            type_line="Creature — Zombie Wizard",
            static_abilities=[
                StaticAbilityDef(
                    ability_type=StaticAbilityType.LORD,
                    power_mod=1,
                    toughness_mod=1,
                    creature_type_filter="Zombie",
                    affects_self=False,
                ),
            ],
        )
        z1 = _creature("Zombie A", type_line="Creature — Zombie")
        z2 = _creature("Zombie B", type_line="Creature — Zombie")

        buffs = calculate_static_buffs([lord, z1, z2], 0)

        # Lord doesn't buff itself (affects_self=False)
        p_lord, t_lord, _ = buffs[lord.instance_id]
        assert p_lord == 0
        assert t_lord == 0

        # Both zombies get +1/+1
        p1, t1, _ = buffs[z1.instance_id]
        assert p1 == 1
        assert t1 == 1

        p2, t2, _ = buffs[z2.instance_id]
        assert p2 == 1
        assert t2 == 1

    def test_lord_does_not_buff_itself(self):
        lord = _creature(
            "Lord of the Undead",
            type_line="Creature — Zombie",
            static_abilities=[
                StaticAbilityDef(
                    ability_type=StaticAbilityType.LORD,
                    power_mod=1,
                    toughness_mod=1,
                    creature_type_filter="Zombie",
                    affects_self=False,
                ),
            ],
        )
        buffs = calculate_static_buffs([lord], 0)
        p, t, _ = buffs[lord.instance_id]
        assert p == 0
        assert t == 0

    def test_lord_only_buffs_matching_type(self):
        lord = _creature(
            "Zombie Lord",
            type_line="Creature — Zombie",
            static_abilities=[
                StaticAbilityDef(
                    ability_type=StaticAbilityType.LORD,
                    power_mod=1,
                    toughness_mod=1,
                    creature_type_filter="Zombie",
                    affects_self=False,
                ),
            ],
        )
        zombie = _creature("Z", type_line="Creature — Zombie")
        elf = _creature("E", type_line="Creature — Elf")

        buffs = calculate_static_buffs([lord, zombie, elf], 0)
        pz, tz, _ = buffs[zombie.instance_id]
        assert pz == 1
        assert tz == 1

        pe, te, _ = buffs[elf.instance_id]
        assert pe == 0
        assert te == 0

    def test_two_lords_stack(self):
        lord1 = _creature(
            "Lord A",
            type_line="Creature — Zombie",
            static_abilities=[
                StaticAbilityDef(
                    ability_type=StaticAbilityType.LORD,
                    power_mod=1,
                    toughness_mod=1,
                    creature_type_filter="Zombie",
                    affects_self=False,
                ),
            ],
        )
        lord2 = _creature(
            "Lord B",
            type_line="Creature — Zombie",
            static_abilities=[
                StaticAbilityDef(
                    ability_type=StaticAbilityType.LORD,
                    power_mod=1,
                    toughness_mod=1,
                    creature_type_filter="Zombie",
                    affects_self=False,
                ),
            ],
        )
        zombie = _creature("Z", type_line="Creature — Zombie")

        buffs = calculate_static_buffs([lord1, lord2, zombie], 0)
        pz, tz, _ = buffs[zombie.instance_id]
        assert pz == 2
        assert tz == 2

        # Each lord buffs the other (both are Zombies)
        p1, t1, _ = buffs[lord1.instance_id]
        assert p1 == 1  # buffed by lord2
        p2, t2, _ = buffs[lord2.instance_id]
        assert p2 == 1  # buffed by lord1

    def test_empty_battlefield(self):
        buffs = calculate_static_buffs([], 0)
        assert buffs == {}

    def test_keyword_grant(self):
        source = _creature(
            "Archetype of Aggression",
            type_line="Creature — Human Warrior",
            static_abilities=[
                StaticAbilityDef(
                    ability_type=StaticAbilityType.KEYWORD_GRANT,
                    granted_keyword="trample",
                    affects_self=False,
                ),
            ],
        )
        other = _creature("Bear", type_line="Creature — Bear")

        buffs = calculate_static_buffs([source, other], 0)
        _, _, kw_source = buffs[source.instance_id]
        _, _, kw_other = buffs[other.instance_id]

        # Source does not grant to itself (affects_self=False)
        assert "trample" not in kw_source
        assert "trample" in kw_other
