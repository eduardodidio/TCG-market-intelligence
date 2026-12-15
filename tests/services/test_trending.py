"""Tests for TrendingService (src/services/trending.py)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

from src.api.schemas.trending import TrendingCardEntry, TrendingResponse
from src.domain.models import TrendingScore
from src.services.trending import TrendingService, _scryfall_image_url

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_score(
    card_id: int = 1,
    *,
    change_pct: Decimal = Decimal("50"),
    change_abs: Decimal = Decimal("5"),
    price_start: Decimal = Decimal("10"),
    price_end: Decimal = Decimal("15"),
    consistency: Decimal = Decimal("0.8"),
    composite_score: Decimal = Decimal("60"),
    observation_count: int = 5,
    observation_density: Decimal = Decimal("0.5"),
    direction: str = "up",
    latest_date: date = date(2026, 1, 15),
) -> TrendingScore:
    return TrendingScore(
        card_id=card_id,
        change_pct=change_pct,
        change_abs=change_abs,
        price_start=price_start,
        price_end=price_end,
        consistency=consistency,
        composite_score=composite_score,
        observation_count=observation_count,
        observation_density=observation_density,
        direction=direction,
        latest_date=latest_date,
    )


def _make_trending_entry(**kwargs) -> TrendingCardEntry:
    defaults = dict(
        card_id=1,
        name_en="Test Card",
        name_pt=None,
        set_code="mh3",
        collector_number="1",
        image_url=None,
        price_start=10.0,
        price_end=15.0,
        change_pct=50.0,
        change_abs=5.0,
        consistency=0.8,
        composite_score=60.0,
        observation_count=5,
        currency="BRL",
    )
    defaults.update(kwargs)
    return TrendingCardEntry(**defaults)


def _make_service(
    *,
    price_data: dict | None = None,
    price_data_user: dict | None = None,
    card_info: dict | None = None,
    query_error: Exception | None = None,
):
    repo = MagicMock()

    if query_error:
        repo.get_trending_price_data.side_effect = query_error
        repo.get_trending_price_data_for_user.side_effect = query_error
    else:
        repo.get_trending_price_data.return_value = price_data or {}
        repo.get_trending_price_data_for_user.return_value = price_data_user or {}

    repo.get_card_info_batch.return_value = card_info or {}

    converter = MagicMock()
    converter.convert.return_value = None
    converter.get_display_rate.return_value = None

    return TrendingService(repo), repo, converter


# ---------------------------------------------------------------------------
# _scryfall_image_url
# ---------------------------------------------------------------------------


class TestScryfallImageUrl:
    def test_valid_set_and_number(self):
        url = _scryfall_image_url("mh3", "42")
        assert url is not None
        assert "mh3" in url
        assert "/42?" in url

    def test_none_set_code(self):
        assert _scryfall_image_url(None, "42") is None

    def test_none_collector_number(self):
        assert _scryfall_image_url("mh3", None) is None

    def test_empty_set_code(self):
        assert _scryfall_image_url("", "42") is None

    def test_empty_collector_number(self):
        assert _scryfall_image_url("mh3", "") is None


# ---------------------------------------------------------------------------
# TrendingService.get_trending — cache behavior
# ---------------------------------------------------------------------------


class TestTrendingCache:
    def test_cache_miss_computes_fresh(self):
        svc, repo, converter = _make_service(price_data={})
        result = svc.get_trending("up", 7, 10, converter, "BRL")
        assert isinstance(result, TrendingResponse)
        assert result.cached is False
        repo.get_trending_price_data.assert_called_once()

    def test_cache_hit_returns_cached(self):
        svc, repo, converter = _make_service(price_data={})
        svc.get_trending("up", 7, 10, converter, "BRL")
        result = svc.get_trending("up", 7, 10, converter, "BRL")
        assert result.cached is True
        # Repo only called once
        assert repo.get_trending_price_data.call_count == 1

    def test_different_directions_separate_cache(self):
        svc, repo, converter = _make_service(price_data={})
        svc.get_trending("up", 7, 10, converter, "BRL")
        svc.get_trending("down", 7, 10, converter, "BRL")
        assert repo.get_trending_price_data.call_count == 2

    def test_different_periods_separate_cache(self):
        svc, repo, converter = _make_service(price_data={})
        svc.get_trending("up", 7, 10, converter, "BRL")
        svc.get_trending("up", 30, 10, converter, "BRL")
        assert repo.get_trending_price_data.call_count == 2

    def test_user_scope_separate_cache(self):
        svc, repo, converter = _make_service(price_data={}, price_data_user={})
        svc.get_trending("up", 7, 10, converter, "BRL", user_id=None)
        svc.get_trending("up", 7, 10, converter, "BRL", user_id=42)
        assert repo.get_trending_price_data.call_count == 1
        assert repo.get_trending_price_data_for_user.call_count == 1

    def test_empty_cache_uses_shorter_ttl(self):
        svc, repo, converter = _make_service(price_data={})
        svc.get_trending("up", 7, 10, converter, "BRL")

        # Manually age the cache entry past empty TTL (2 min) but within normal TTL (30 min)
        key = "up:7:all"
        cached_at, cached_response = svc._cache[key]
        svc._cache[key] = (cached_at - timedelta(minutes=3), cached_response)

        svc.get_trending("up", 7, 10, converter, "BRL")
        # Should recompute because empty cache TTL expired
        assert repo.get_trending_price_data.call_count == 2

    def test_invalidate_cache_clears_all(self):
        svc, repo, converter = _make_service(price_data={})
        svc.get_trending("up", 7, 10, converter, "BRL")
        svc.invalidate_cache()
        svc.get_trending("up", 7, 10, converter, "BRL")
        assert repo.get_trending_price_data.call_count == 2


# ---------------------------------------------------------------------------
# TrendingService.get_trending — data flow
# ---------------------------------------------------------------------------


class TestTrendingComputation:
    def test_computes_scores_from_price_data(self):
        prices = {
            1: [
                (date(2026, 1, 1), Decimal("10")),
                (date(2026, 1, 2), Decimal("11")),
                (date(2026, 1, 3), Decimal("12")),
                (date(2026, 1, 4), Decimal("13")),
            ],
        }
        card_info = {1: ("Test Card", "Carta Teste", "mh3", "42")}
        svc, _, converter = _make_service(price_data=prices, card_info=card_info)
        result = svc.get_trending("up", 7, 10, converter, "BRL")
        assert len(result.cards) >= 1
        assert result.cards[0].card_id == 1
        assert result.cards[0].name_en == "Test Card"
        assert result.cards[0].name_pt == "Carta Teste"
        assert result.cards[0].set_code == "mh3"

    def test_missing_card_info_uses_unknown(self):
        prices = {
            1: [
                (date(2026, 1, 1), Decimal("10")),
                (date(2026, 1, 2), Decimal("15")),
                (date(2026, 1, 3), Decimal("20")),
                (date(2026, 1, 4), Decimal("25")),
            ],
        }
        svc, _, converter = _make_service(price_data=prices, card_info={})
        result = svc.get_trending("up", 7, 10, converter, "BRL")
        if result.cards:
            assert result.cards[0].name_en == "Unknown"

    def test_query_error_returns_empty_and_no_cache(self):
        svc, repo, converter = _make_service(query_error=RuntimeError("DB timeout"))
        result = svc.get_trending("up", 7, 10, converter, "BRL")
        assert result.cards == []
        # Should NOT be cached on error
        assert svc._cache == {}

    def test_response_fields(self):
        svc, _, converter = _make_service(price_data={})
        result = svc.get_trending("down", 30, 5, converter, "BRL")
        assert result.period == "30d"
        assert result.direction == "down"
        assert result.computed_at is not None


# ---------------------------------------------------------------------------
# TrendingService._apply_currency
# ---------------------------------------------------------------------------


class TestApplyCurrency:
    def test_brl_pass_through(self):
        svc, _, converter = _make_service()
        entry = _make_trending_entry()
        resp = TrendingResponse(
            cards=[entry],
            period="7d",
            direction="up",
            computed_at=datetime.now(),
            cached=False,
        )
        result = svc._apply_currency(resp, converter, "BRL", 10, cached=True)
        assert result.cards[0].currency == "BRL"
        assert result.cached is True

    def test_non_brl_without_rate_falls_back(self):
        svc, _, converter = _make_service()
        converter.get_display_rate.return_value = None
        entry = _make_trending_entry()
        resp = TrendingResponse(
            cards=[entry],
            period="7d",
            direction="up",
            computed_at=datetime.now(),
            cached=False,
        )
        result = svc._apply_currency(resp, converter, "USD", 10, cached=False)
        assert result.cards[0].currency == "BRL"

    def test_non_brl_with_rate_converts(self):
        svc, _, converter = _make_service()
        converter.get_display_rate.return_value = Decimal("5.0")
        converter.convert.return_value = Decimal("2.00")
        entry = _make_trending_entry(price_start=10.0, price_end=15.0, change_abs=5.0)
        resp = TrendingResponse(
            cards=[entry],
            period="7d",
            direction="up",
            computed_at=datetime.now(),
            cached=False,
        )
        result = svc._apply_currency(resp, converter, "USD", 10, cached=False)
        assert result.cards[0].currency == "USD"
        assert result.cards[0].price_start == 2.0

    def test_limit_applied(self):
        svc, _, converter = _make_service()
        entries = [_make_trending_entry(card_id=i) for i in range(5)]
        resp = TrendingResponse(
            cards=entries,
            period="7d",
            direction="up",
            computed_at=datetime.now(),
            cached=False,
        )
        result = svc._apply_currency(resp, converter, "BRL", 2, cached=False)
        assert len(result.cards) == 2

    def test_pila_currency_pass_through(self):
        svc, _, converter = _make_service()
        entry = _make_trending_entry()
        resp = TrendingResponse(
            cards=[entry],
            period="7d",
            direction="up",
            computed_at=datetime.now(),
            cached=False,
        )
        result = svc._apply_currency(resp, converter, "PILA", 10, cached=False)
        assert result.cards[0].currency == "PILA"

    def test_conversion_returns_none_uses_original(self):
        svc, _, converter = _make_service()
        converter.get_display_rate.return_value = Decimal("5.0")
        converter.convert.return_value = None
        entry = _make_trending_entry(price_start=10.0, price_end=15.0, change_abs=5.0)
        resp = TrendingResponse(
            cards=[entry],
            period="7d",
            direction="up",
            computed_at=datetime.now(),
            cached=False,
        )
        result = svc._apply_currency(resp, converter, "USD", 10, cached=False)
        assert result.cards[0].price_start == 10.0
