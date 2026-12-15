"""Tests for MarketDataService (src/services/market_data.py)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

from src.api.schemas.market_data import MarketSummary, MoverInfo, MoversResult
from src.services.aggregate_cache import AggregateCache
from src.services.market_data import PERIOD_MAP, MarketDataService

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _obs(median_price, observed_at=None):
    """Build a minimal observation-like object."""
    o = MagicMock()
    o.median_price = median_price
    o.observed_at = observed_at or date(2026, 1, 1)
    return o


def _make_service(
    *,
    batch_prices: dict | None = None,
    movers: tuple | None = None,
    market_stats: dict | None = None,
    convert_return: Decimal | None = None,
    display_rate: Decimal | None = None,
    cache: AggregateCache | None = None,
):
    repo = MagicMock()
    repo.get_latest_prices_batch.return_value = batch_prices or {}
    repo.get_movers.return_value = movers or ([], [])
    repo.get_market_stats.return_value = market_stats or {
        "total_cards": 0,
        "total_observations": 0,
        "avg_price": None,
        "date_range_start": None,
        "date_range_end": None,
    }

    converter = MagicMock()
    converter.convert.return_value = convert_return
    converter.get_display_rate.return_value = display_rate

    svc = MarketDataService(repo, converter, cache=cache)
    return svc, repo, converter


# ---------------------------------------------------------------------------
# PERIOD_MAP
# ---------------------------------------------------------------------------


class TestPeriodMap:
    def test_all_expected_keys(self):
        assert set(PERIOD_MAP) == {"24h", "7d", "30d", "90d", "180d", "1y", "3y"}

    def test_values_ascending(self):
        vals = list(PERIOD_MAP.values())
        assert vals == sorted(vals)


# ---------------------------------------------------------------------------
# get_latest_price
# ---------------------------------------------------------------------------


class TestGetLatestPrice:
    def test_returns_none_when_no_observation(self):
        svc, _, _ = _make_service(batch_prices={})
        result = svc.get_latest_price(42)
        assert result is None

    def test_returns_brl_price_when_no_conversion_needed(self):
        svc, _, converter = _make_service(
            batch_prices={1: _obs(Decimal("10.50"))},
            convert_return=None,
        )
        result = svc.get_latest_price(1, currency="BRL")
        assert result is not None
        assert result.card_id == 1
        assert result.latest_price == Decimal("10.50")
        assert result.currency == "BRL"

    def test_applies_currency_conversion(self):
        svc, _, converter = _make_service(
            batch_prices={1: _obs(Decimal("10.00"))},
            convert_return=Decimal("2.00"),
        )
        result = svc.get_latest_price(1, currency="USD")
        assert result is not None
        assert result.latest_price == Decimal("2.00")
        assert result.currency == "USD"

    def test_falls_back_to_brl_when_conversion_fails(self):
        svc, _, converter = _make_service(
            batch_prices={1: _obs(Decimal("10.00"))},
            convert_return=None,
        )
        result = svc.get_latest_price(1, currency="USD")
        assert result is not None
        assert result.currency == "BRL"
        assert result.latest_price == Decimal("10.00")

    def test_none_price_in_observation(self):
        svc, _, _ = _make_service(
            batch_prices={1: _obs(None)},
            convert_return=None,
        )
        result = svc.get_latest_price(1)
        assert result is not None
        assert result.latest_price is None

    def test_uses_cache_on_second_call(self):
        svc, repo, _ = _make_service(
            batch_prices={1: _obs(Decimal("5.00"))},
            convert_return=None,
        )
        svc.get_latest_price(1)
        svc.get_latest_price(1)
        # Should only call repo once
        assert repo.get_latest_prices_batch.call_count == 1


# ---------------------------------------------------------------------------
# get_cards_with_prices
# ---------------------------------------------------------------------------


class TestGetCardsWithPrices:
    def test_empty_list(self):
        svc, _, _ = _make_service()
        result = svc.get_cards_with_prices([])
        assert result == {}

    def test_multiple_cards(self):
        svc, _, _ = _make_service(
            batch_prices={
                1: _obs(Decimal("5.00")),
                2: _obs(Decimal("15.00")),
            },
            convert_return=None,
        )
        result = svc.get_cards_with_prices([1, 2])
        assert 1 in result
        assert 2 in result
        assert result[1].latest_price == Decimal("5.00")
        assert result[2].latest_price == Decimal("15.00")

    def test_missing_cards_excluded(self):
        svc, _, _ = _make_service(
            batch_prices={1: _obs(Decimal("5.00"))},
            convert_return=None,
        )
        result = svc.get_cards_with_prices([1, 99])
        assert 1 in result
        assert 99 not in result

    def test_uses_cache_for_known_cards(self):
        svc, repo, _ = _make_service(
            batch_prices={1: _obs(Decimal("5.00"))},
            convert_return=None,
        )
        # First call fetches from repo
        svc.get_cards_with_prices([1])
        # Second call should use cache (repo not called again for card 1)
        repo.get_latest_prices_batch.return_value = {2: _obs(Decimal("10.00"))}
        result = svc.get_cards_with_prices([1, 2])
        assert 1 in result
        assert 2 in result


# ---------------------------------------------------------------------------
# get_top_movers
# ---------------------------------------------------------------------------


class TestGetTopMovers:
    def test_empty_movers(self):
        svc, _, _ = _make_service(movers=([], []))
        result = svc.get_top_movers()
        assert isinstance(result, MoversResult)
        assert result.gainers == []
        assert result.losers == []

    def test_default_period(self):
        svc, repo, _ = _make_service(movers=([], []))
        svc.get_top_movers()
        repo.get_movers.assert_called_once_with(days=30, limit=10)

    def test_custom_period_and_limit(self):
        svc, repo, _ = _make_service(movers=([], []))
        svc.get_top_movers(period="7d", limit=5)
        repo.get_movers.assert_called_once_with(days=7, limit=5)

    def test_unknown_period_defaults_to_30(self):
        svc, repo, _ = _make_service(movers=([], []))
        svc.get_top_movers(period="unknown")
        repo.get_movers.assert_called_once_with(days=30, limit=10)

    def test_builds_mover_info_from_tuples(self):
        raw_gainer = (1, "Card A", "Carta A", "mh3", Decimal("5"), Decimal("10"), Decimal("100"))
        raw_loser = (2, "Card B", None, "fdn", Decimal("20"), Decimal("10"), Decimal("-50"))
        svc, _, converter = _make_service(
            movers=([raw_gainer], [raw_loser]),
            convert_return=None,
            display_rate=None,
        )
        result = svc.get_top_movers(currency="BRL")
        assert len(result.gainers) == 1
        assert len(result.losers) == 1
        assert result.gainers[0].card_id == 1
        assert result.gainers[0].name_en == "Card A"
        assert result.losers[0].card_id == 2
        assert result.losers[0].change_pct == Decimal("-50")

    def test_repo_exception_returns_empty(self):
        svc, repo, _ = _make_service()
        repo.get_movers.side_effect = RuntimeError("DB error")
        result = svc.get_top_movers()
        assert result.gainers == []
        assert result.losers == []

    def test_caches_movers(self):
        svc, repo, _ = _make_service(movers=([], []))
        svc.get_top_movers(period="7d")
        svc.get_top_movers(period="7d")
        assert repo.get_movers.call_count == 1


# ---------------------------------------------------------------------------
# get_market_summary
# ---------------------------------------------------------------------------


class TestGetMarketSummary:
    def test_basic_summary(self):
        stats = {
            "total_cards": 100,
            "total_observations": 500,
            "avg_price": 12.50,
            "date_range_start": date(2026, 1, 1),
            "date_range_end": date(2026, 6, 1),
        }
        svc, _, _ = _make_service(market_stats=stats, convert_return=None)
        result = svc.get_market_summary()
        assert isinstance(result, MarketSummary)
        assert result.total_cards == 100
        assert result.total_observations == 500
        assert result.avg_price == Decimal("12.5")
        assert result.currency == "BRL"

    def test_none_avg_price(self):
        stats = {
            "total_cards": 0,
            "total_observations": 0,
            "avg_price": None,
            "date_range_start": None,
            "date_range_end": None,
        }
        svc, _, _ = _make_service(market_stats=stats)
        result = svc.get_market_summary()
        assert result.avg_price is None

    def test_currency_conversion_applied(self):
        stats = {
            "total_cards": 10,
            "total_observations": 50,
            "avg_price": 100.0,
            "date_range_start": date(2026, 1, 1),
            "date_range_end": date(2026, 6, 1),
        }
        svc, _, converter = _make_service(
            market_stats=stats,
            convert_return=Decimal("20.00"),
            display_rate=Decimal("5.0"),
        )
        result = svc.get_market_summary(currency="USD")
        assert result.currency == "USD"
        assert result.avg_price == Decimal("20.00")

    def test_currency_fallback_on_failed_conversion(self):
        stats = {
            "total_cards": 10,
            "total_observations": 50,
            "avg_price": 100.0,
            "date_range_start": None,
            "date_range_end": None,
        }
        svc, _, converter = _make_service(
            market_stats=stats,
            convert_return=None,
            display_rate=Decimal("5.0"),
        )
        result = svc.get_market_summary(currency="USD")
        assert result.currency == "BRL"

    def test_caches_market_summary(self):
        stats = {
            "total_cards": 1,
            "total_observations": 1,
            "avg_price": None,
            "date_range_start": None,
            "date_range_end": None,
        }
        svc, repo, _ = _make_service(market_stats=stats)
        svc.get_market_summary()
        svc.get_market_summary()
        assert repo.get_market_stats.call_count == 1

    def test_game_filter(self):
        stats = {
            "total_cards": 5,
            "total_observations": 10,
            "avg_price": None,
            "date_range_start": None,
            "date_range_end": None,
        }
        svc, repo, _ = _make_service(market_stats=stats)
        svc.get_market_summary(game="magic")
        repo.get_market_stats.assert_called_once_with(game="magic")


# ---------------------------------------------------------------------------
# invalidate_cards
# ---------------------------------------------------------------------------


class TestInvalidateCards:
    def test_invalidates_card_and_global_tags(self):
        cache = AggregateCache()
        svc, _, _ = _make_service(cache=cache)
        # Populate some cache entries
        cache.set("latest_price:1", {"test": True}, tags={"card:1"})
        cache.set("movers:7d:10", {"test": True}, tags={"movers:7d"})
        cache.set("market_summary:all", {"test": True}, tags={"market_summary"})

        svc.invalidate_cards([1])

        assert cache.get("latest_price:1") is None
        assert cache.get("movers:7d:10") is None
        assert cache.get("market_summary:all") is None


# ---------------------------------------------------------------------------
# _resolve_currency
# ---------------------------------------------------------------------------


class TestResolveCurrency:
    def test_brl_always_resolves(self):
        svc, _, _ = _make_service()
        assert svc._resolve_currency("BRL") == "BRL"

    def test_pila_always_resolves(self):
        svc, _, _ = _make_service()
        assert svc._resolve_currency("PILA") == "PILA"

    def test_usd_falls_back_when_no_rate(self):
        svc, _, converter = _make_service(display_rate=None)
        assert svc._resolve_currency("USD") == "BRL"

    def test_usd_resolves_when_rate_available(self):
        svc, _, converter = _make_service(display_rate=Decimal("5.0"))
        assert svc._resolve_currency("USD") == "USD"


# ---------------------------------------------------------------------------
# _build_price_info
# ---------------------------------------------------------------------------


class TestBuildPriceInfo:
    def test_with_conversion(self):
        svc, _, converter = _make_service(convert_return=Decimal("2.00"))
        raw = {"card_id": 1, "price": Decimal("10.00"), "date": date(2026, 1, 1)}
        result = svc._build_price_info(raw, "USD")
        assert result.latest_price == Decimal("2.00")
        assert result.currency == "USD"

    def test_without_conversion_fallback(self):
        svc, _, _ = _make_service(convert_return=None)
        raw = {"card_id": 1, "price": Decimal("10.00"), "date": date(2026, 1, 1)}
        result = svc._build_price_info(raw, "USD")
        assert result.latest_price == Decimal("10.00")
        assert result.currency == "BRL"

    def test_none_price(self):
        svc, _, _ = _make_service(convert_return=None)
        raw = {"card_id": 1, "price": None, "date": date(2026, 1, 1)}
        result = svc._build_price_info(raw, "BRL")
        assert result.latest_price is None


# ---------------------------------------------------------------------------
# _build_mover_info
# ---------------------------------------------------------------------------


class TestBuildMoverInfo:
    def test_builds_from_tuple(self):
        svc, _, converter = _make_service(convert_return=Decimal("1.00"))
        raw = (1, "CardA", "CartaA", "mh3", Decimal("5"), Decimal("10"), Decimal("100"))
        result = svc._build_mover_info(raw, date(2026, 1, 1), "USD")
        assert isinstance(result, MoverInfo)
        assert result.card_id == 1
        assert result.name_en == "CardA"
        assert result.name_pt == "CartaA"
        assert result.set_code == "mh3"
        assert result.change_pct == Decimal("100")
        assert result.currency == "USD"
