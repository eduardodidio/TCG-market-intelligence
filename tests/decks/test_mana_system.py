"""Tests for src/decks/mana_system.py — F217 Mana System."""

from src.decks.mana_system import (
    ManaPool,
    auto_pay,
    auto_tap_lands,
    can_cast,
    land_produces,
    parse_mana_cost,
)


class TestParsManaCost:
    def test_parse_basic_cost(self):
        cost = parse_mana_cost("{2}{W}{U}")
        assert cost.colorless == 2
        assert cost.white == 1
        assert cost.blue == 1
        assert cost.cmc == 4

    def test_parse_mono_color(self):
        cost = parse_mana_cost("{R}{R}{R}")
        assert cost.red == 3
        assert cost.cmc == 3

    def test_parse_colorless_only(self):
        cost = parse_mana_cost("{5}")
        assert cost.colorless == 5
        assert cost.cmc == 5

    def test_parse_zero_cost(self):
        cost = parse_mana_cost("{0}")
        assert cost.cmc == 0

    def test_parse_x_cost(self):
        cost = parse_mana_cost("{X}{R}")
        assert cost.x_count == 1
        assert cost.red == 1
        # X counts as 0 for CMC
        assert cost.cmc == 1

    def test_parse_hybrid(self):
        cost = parse_mana_cost("{W/U}{R}")
        assert cost.hybrid == [("W", "U")]
        assert cost.red == 1
        assert cost.cmc == 2

    def test_parse_phyrexian(self):
        cost = parse_mana_cost("{W/P}")
        assert cost.phyrexian == ["W"]
        assert cost.cmc == 1

    def test_parse_empty(self):
        cost = parse_mana_cost(None)
        assert cost.cmc == 0
        cost2 = parse_mana_cost("")
        assert cost2.cmc == 0

    def test_cmc_includes_all(self):
        cost = parse_mana_cost("{2}{W}{U}{B/R}")
        assert cost.cmc == 5  # 2 + W + U + hybrid

    def test_colors_property(self):
        cost = parse_mana_cost("{W}{U}{B/R}")
        assert cost.colors == {"W", "U", "B", "R"}

    def test_snow_mana(self):
        cost = parse_mana_cost("{S}{S}")
        assert cost.colorless == 2


class TestLandProduces:
    def test_plains(self):
        assert land_produces("Basic Land - Plains", None) == ["W"]

    def test_island(self):
        assert land_produces("Basic Land - Island", None) == ["U"]

    def test_swamp(self):
        assert land_produces("Basic Land - Swamp", None) == ["B"]

    def test_mountain(self):
        assert land_produces("Basic Land - Mountain", None) == ["R"]

    def test_forest(self):
        assert land_produces("Basic Land - Forest", None) == ["G"]

    def test_dual_land(self):
        colors = land_produces("Land - Plains Island", None)
        assert "W" in colors
        assert "U" in colors

    def test_tri_land(self):
        colors = land_produces("Land - Island Swamp Mountain", None)
        assert set(colors) >= {"U", "B", "R"}

    def test_oracle_add(self):
        colors = land_produces("Land", "{T}: Add {R} or {G}.")
        assert "R" in colors
        assert "G" in colors

    def test_unknown_land(self):
        assert land_produces("Land", None) == ["C"]

    def test_non_land(self):
        assert land_produces("Creature - Elf", None) == []

    def test_none_type_line(self):
        assert land_produces(None, None) == ["C"]


class TestCanCastAndAutoPay:
    def test_can_cast_exact(self):
        pool = ManaPool(W=1, U=1)
        cost = parse_mana_cost("{W}{U}")
        assert can_cast(pool, cost) is True

    def test_can_cast_overpay(self):
        pool = ManaPool(W=3, U=2)
        cost = parse_mana_cost("{W}{U}")
        assert can_cast(pool, cost) is True

    def test_cannot_cast_underpay(self):
        pool = ManaPool(W=1)
        cost = parse_mana_cost("{2}{W}{U}")
        assert can_cast(pool, cost) is False

    def test_cannot_cast_wrong_color(self):
        pool = ManaPool(R=5)
        cost = parse_mana_cost("{W}")
        assert can_cast(pool, cost) is False

    def test_auto_pay_deducts(self):
        pool = ManaPool(W=2, U=1)
        cost = parse_mana_cost("{W}{U}")
        result = auto_pay(pool, cost)
        assert result is True
        assert pool.W == 1
        assert pool.U == 0

    def test_auto_pay_fails_unchanged(self):
        pool = ManaPool(W=1)
        cost = parse_mana_cost("{W}{U}")
        result = auto_pay(pool, cost)
        assert result is False
        assert pool.W == 1  # unchanged

    def test_hybrid_resolution(self):
        pool = ManaPool(W=2)
        cost = parse_mana_cost("{W/U}")
        assert auto_pay(pool, cost) is True
        assert pool.W == 1

    def test_generic_from_any(self):
        pool = ManaPool(R=3)
        cost = parse_mana_cost("{2}")
        assert auto_pay(pool, cost) is True
        assert pool.R == 1

    def test_x_cost(self):
        pool = ManaPool(R=5)
        cost = parse_mana_cost("{X}{R}")
        assert can_cast(pool, cost, x_value=3) is True

    def test_mana_pool_empty(self):
        pool = ManaPool(W=2, U=3)
        pool.empty()
        assert pool.total() == 0

    def test_mana_pool_to_from_dict(self):
        pool = ManaPool(W=1, U=2)
        d = pool.to_dict()
        pool2 = ManaPool.from_dict(d)
        assert pool2.W == 1
        assert pool2.U == 2


class TestAutoTapLands:
    def test_tap_single_color(self):
        lands = [
            {
                "instance_id": "p1",
                "type_line": "Basic Land - Plains",
                "oracle_text": None,
                "tapped": False,
            },
            {
                "instance_id": "p2",
                "type_line": "Basic Land - Plains",
                "oracle_text": None,
                "tapped": False,
            },
            {
                "instance_id": "p3",
                "type_line": "Basic Land - Plains",
                "oracle_text": None,
                "tapped": False,
            },
        ]
        cost = parse_mana_cost("{2}{W}")
        result = auto_tap_lands(lands, cost)
        assert len(result) >= 3

    def test_insufficient_lands(self):
        lands = [
            {
                "instance_id": "p1",
                "type_line": "Basic Land - Plains",
                "oracle_text": None,
                "tapped": False,
            },
        ]
        cost = parse_mana_cost("{2}{W}")
        result = auto_tap_lands(lands, cost)
        assert result == []

    def test_colorless_only(self):
        lands = [
            {
                "instance_id": "p1",
                "type_line": "Basic Land - Plains",
                "oracle_text": None,
                "tapped": False,
            },
            {
                "instance_id": "p2",
                "type_line": "Basic Land - Island",
                "oracle_text": None,
                "tapped": False,
            },
            {
                "instance_id": "p3",
                "type_line": "Basic Land - Mountain",
                "oracle_text": None,
                "tapped": False,
            },
        ]
        cost = parse_mana_cost("{3}")
        result = auto_tap_lands(lands, cost)
        assert len(result) == 3

    def test_zero_cost(self):
        lands = [
            {
                "instance_id": "p1",
                "type_line": "Basic Land - Plains",
                "oracle_text": None,
                "tapped": False,
            },
        ]
        cost = parse_mana_cost("{0}")
        result = auto_tap_lands(lands, cost)
        assert result == []

    def test_tapped_lands_skipped(self):
        lands = [
            {
                "instance_id": "p1",
                "type_line": "Basic Land - Plains",
                "oracle_text": None,
                "tapped": True,
            },
            {
                "instance_id": "p2",
                "type_line": "Basic Land - Plains",
                "oracle_text": None,
                "tapped": False,
            },
        ]
        cost = parse_mana_cost("{W}")
        result = auto_tap_lands(lands, cost)
        assert result == ["p2"]
