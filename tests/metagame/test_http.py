"""Tests for PoliteFetcher (src/metagame/http.py)."""

from __future__ import annotations

import json
import time
from unittest.mock import MagicMock

import httpx
import pytest

from src.metagame.http import (
    FetchError,
    PoliteFetcher,
    RobotsDisallowed,
    _parse_retry_after,
    _RetryableError,
    _wait,
)

# ---------------------------------------------------------------------------
# _parse_retry_after
# ---------------------------------------------------------------------------


class TestParseRetryAfter:
    def test_valid_integer(self):
        assert _parse_retry_after("5") == 5.0

    def test_valid_float(self):
        assert _parse_retry_after("2.5") == 2.5

    def test_none_returns_none(self):
        assert _parse_retry_after(None) is None

    def test_empty_string(self):
        assert _parse_retry_after("") is None

    def test_negative_returns_none(self):
        assert _parse_retry_after("-1") is None

    def test_caps_at_max(self):
        result = _parse_retry_after("999999")
        assert result == 300.0

    def test_non_numeric_returns_none(self):
        assert _parse_retry_after("Thu, 01 Dec 2026 16:00:00 GMT") is None

    def test_whitespace_stripped(self):
        assert _parse_retry_after("  10  ") == 10.0


# ---------------------------------------------------------------------------
# _wait (backoff function for tenacity)
# ---------------------------------------------------------------------------


class TestWait:
    def test_uses_retry_after_when_present(self):
        state = MagicMock()
        exc = _RetryableError("429", retry_after=7.0)
        state.outcome.exception.return_value = exc
        assert _wait(state) == 7.0

    def test_exponential_backoff_attempt_1(self):
        state = MagicMock()
        state.outcome.exception.return_value = _RetryableError("500")
        state.attempt_number = 1
        assert _wait(state) == 1.0

    def test_exponential_backoff_attempt_2(self):
        state = MagicMock()
        state.outcome.exception.return_value = _RetryableError("500")
        state.attempt_number = 2
        assert _wait(state) == 2.0

    def test_exponential_backoff_attempt_3(self):
        state = MagicMock()
        state.outcome.exception.return_value = _RetryableError("500")
        state.attempt_number = 3
        assert _wait(state) == 4.0

    def test_no_outcome(self):
        state = MagicMock()
        state.outcome = None
        state.attempt_number = 1
        assert _wait(state) == 1.0


# ---------------------------------------------------------------------------
# PoliteFetcher — cache
# ---------------------------------------------------------------------------


class TestPoliteFetcherCache:
    def test_write_and_read_cache(self, tmp_path):
        clock_time = [1000.0]
        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            ttl_hours=1,
            wall_clock=lambda: clock_time[0],
        )
        fetcher._write_cache("https://example.com/page", "hello world")
        result = fetcher._read_cache("https://example.com/page", ttl_hours=1)
        assert result == "hello world"

    def test_cache_expired(self, tmp_path):
        clock_time = [1000.0]

        def wall():
            return clock_time[0]

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            ttl_hours=1,
            wall_clock=wall,
        )
        fetcher._write_cache("https://example.com/page", "hello")
        # Advance time past TTL
        clock_time[0] = 1000.0 + 3601
        result = fetcher._read_cache("https://example.com/page", ttl_hours=1)
        assert result is None

    def test_cache_ttl_zero_always_misses(self, tmp_path):
        fetcher = PoliteFetcher(cache_dir=tmp_path / "cache")
        fetcher._write_cache("https://example.com/page", "data")
        result = fetcher._read_cache("https://example.com/page", ttl_hours=0)
        assert result is None

    def test_cache_url_mismatch(self, tmp_path):
        """Cache file URL metadata must match for a hit."""
        clock_time = [1000.0]
        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            wall_clock=lambda: clock_time[0],
        )
        fetcher._write_cache("https://example.com/a", "data-a")
        # Corrupt the meta to have a different URL
        body_path, meta_path = fetcher._cache_paths("https://example.com/a")
        meta = json.loads(meta_path.read_text())
        meta["url"] = "https://example.com/b"
        meta_path.write_text(json.dumps(meta))

        result = fetcher._read_cache("https://example.com/a", ttl_hours=1)
        assert result is None

    def test_cache_missing_files_returns_none(self, tmp_path):
        fetcher = PoliteFetcher(cache_dir=tmp_path / "cache")
        result = fetcher._read_cache("https://example.com/nonexistent", ttl_hours=1)
        assert result is None


# ---------------------------------------------------------------------------
# PoliteFetcher — throttle
# ---------------------------------------------------------------------------


class TestPoliteFetcherThrottle:
    def test_no_sleep_on_first_request(self):
        sleeps = []
        fetcher = PoliteFetcher(
            min_interval_s=3.0,
            clock=time.monotonic,
            sleep=sleeps.append,
        )
        fetcher._throttle("example.com", 3.0)
        assert sleeps == []

    def test_sleeps_on_rapid_second_request(self):
        sleeps = []
        t = [0.0]

        def clock():
            return t[0]

        fetcher = PoliteFetcher(
            min_interval_s=3.0,
            clock=clock,
            sleep=lambda s: sleeps.append(s),
        )
        fetcher._throttle("example.com", 3.0)
        t[0] = 1.0  # Only 1s elapsed
        fetcher._throttle("example.com", 3.0)
        assert len(sleeps) == 1
        assert sleeps[0] == pytest.approx(2.0)

    def test_no_sleep_after_interval(self):
        sleeps = []
        t = [0.0]

        def clock():
            return t[0]

        fetcher = PoliteFetcher(
            min_interval_s=3.0,
            clock=clock,
            sleep=lambda s: sleeps.append(s),
        )
        fetcher._throttle("example.com", 3.0)
        t[0] = 5.0  # 5s elapsed, well past interval
        fetcher._throttle("example.com", 3.0)
        assert sleeps == []


# ---------------------------------------------------------------------------
# PoliteFetcher — robots
# ---------------------------------------------------------------------------


class TestPoliteFetcherRobots:
    def test_robots_disallowed_raises(self, tmp_path):
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 200
        resp.text = "User-agent: *\nDisallow: /private/"
        client.get.return_value = resp

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
        )

        with pytest.raises(RobotsDisallowed):
            fetcher._check_robots("https://example.com/private/data")

    def test_robots_allows_path(self, tmp_path):
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 200
        resp.text = "User-agent: *\nDisallow: /private/"
        client.get.return_value = resp

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
        )
        # Should not raise
        fetcher._check_robots("https://example.com/public/data")

    def test_robots_404_allows_all(self, tmp_path):
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 404
        client.get.return_value = resp

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
        )
        # 404 robots.txt means allow all
        fetcher._check_robots("https://example.com/anything")

    def test_robots_401_disallows_all(self, tmp_path):
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 401
        client.get.return_value = resp

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
        )
        with pytest.raises(RobotsDisallowed):
            fetcher._check_robots("https://example.com/anything")

    def test_robots_500_disallows_all(self, tmp_path):
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 500
        client.get.return_value = resp

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
        )
        with pytest.raises(RobotsDisallowed):
            fetcher._check_robots("https://example.com/anything")

    def test_robots_network_error_disallows(self, tmp_path):
        client = MagicMock()
        client.get.side_effect = httpx.ConnectError("connection refused")

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
        )
        with pytest.raises(RobotsDisallowed):
            fetcher._check_robots("https://example.com/anything")

    def test_robots_cached_per_origin(self, tmp_path):
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 200
        resp.text = "User-agent: *\nAllow: /"
        client.get.return_value = resp

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
        )
        fetcher._check_robots("https://example.com/page1")
        fetcher._check_robots("https://example.com/page2")
        # robots.txt fetched only once per origin
        assert client.get.call_count == 1


# ---------------------------------------------------------------------------
# PoliteFetcher — fetch
# ---------------------------------------------------------------------------


class TestPoliteFetcherFetch:
    def _fetcher(self, tmp_path, client):
        return PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
            min_interval_s=0,
        )

    def test_fetch_once_success(self, tmp_path):
        client = MagicMock()
        # robots.txt
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        # actual page
        page_resp = MagicMock()
        page_resp.status_code = 200
        page_resp.text = "page content"
        client.get.side_effect = [robots_resp, page_resp]

        fetcher = self._fetcher(tmp_path, client)
        result = fetcher._fetch_once("https://example.com/page")
        assert result == "page content"

    def test_fetch_once_429_raises_retryable(self, tmp_path):
        client = MagicMock()
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        page_resp = MagicMock()
        page_resp.status_code = 429
        page_resp.headers = {"Retry-After": "10"}
        client.get.side_effect = [robots_resp, page_resp]

        fetcher = self._fetcher(tmp_path, client)
        with pytest.raises(_RetryableError) as exc_info:
            fetcher._fetch_once("https://example.com/page")
        assert exc_info.value.retry_after == 10.0

    def test_fetch_once_500_raises_retryable(self, tmp_path):
        client = MagicMock()
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        page_resp = MagicMock()
        page_resp.status_code = 500
        page_resp.headers = {}
        client.get.side_effect = [robots_resp, page_resp]

        fetcher = self._fetcher(tmp_path, client)
        with pytest.raises(_RetryableError):
            fetcher._fetch_once("https://example.com/page")

    def test_fetch_once_403_raises_fetch_error(self, tmp_path):
        client = MagicMock()
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        page_resp = MagicMock()
        page_resp.status_code = 403
        client.get.side_effect = [robots_resp, page_resp]

        fetcher = self._fetcher(tmp_path, client)
        with pytest.raises(FetchError):
            fetcher._fetch_once("https://example.com/page")

    def test_fetch_once_timeout_raises_retryable(self, tmp_path):
        client = MagicMock()
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        client.get.side_effect = [robots_resp, httpx.TimeoutException("timed out")]

        fetcher = self._fetcher(tmp_path, client)
        with pytest.raises(_RetryableError):
            fetcher._fetch_once("https://example.com/page")

    def test_fetch_once_network_error_raises_fetch_error(self, tmp_path):
        client = MagicMock()
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        client.get.side_effect = [robots_resp, httpx.ConnectError("refused")]

        fetcher = self._fetcher(tmp_path, client)
        with pytest.raises(FetchError):
            fetcher._fetch_once("https://example.com/page")


# ---------------------------------------------------------------------------
# PoliteFetcher — get_json
# ---------------------------------------------------------------------------


class TestGetJson:
    def test_valid_json_dict(self, tmp_path):
        client = MagicMock()
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        page_resp = MagicMock()
        page_resp.status_code = 200
        page_resp.text = '{"key": "value"}'
        client.get.side_effect = [robots_resp, page_resp]

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
            min_interval_s=0,
        )
        result = fetcher.get_json("https://example.com/api", use_cache=False)
        assert result == {"key": "value"}

    def test_valid_json_list(self, tmp_path):
        client = MagicMock()
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        page_resp = MagicMock()
        page_resp.status_code = 200
        page_resp.text = "[1, 2, 3]"
        client.get.side_effect = [robots_resp, page_resp]

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
            min_interval_s=0,
        )
        result = fetcher.get_json("https://example.com/api", use_cache=False)
        assert result == [1, 2, 3]

    def test_invalid_json_raises_fetch_error(self, tmp_path):
        client = MagicMock()
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        page_resp = MagicMock()
        page_resp.status_code = 200
        page_resp.text = "not json"
        client.get.side_effect = [robots_resp, page_resp]

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
            min_interval_s=0,
        )
        with pytest.raises(FetchError, match="invalid JSON"):
            fetcher.get_json("https://example.com/api", use_cache=False)

    def test_non_dict_non_list_json_raises(self, tmp_path):
        client = MagicMock()
        robots_resp = MagicMock()
        robots_resp.status_code = 200
        robots_resp.text = "User-agent: *\nAllow: /"
        page_resp = MagicMock()
        page_resp.status_code = 200
        page_resp.text = '"just a string"'
        client.get.side_effect = [robots_resp, page_resp]

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            sleep=lambda s: None,
            min_interval_s=0,
        )
        with pytest.raises(FetchError, match="unexpected JSON type"):
            fetcher.get_json("https://example.com/api", use_cache=False)


# ---------------------------------------------------------------------------
# PoliteFetcher — interval_for
# ---------------------------------------------------------------------------


class TestIntervalFor:
    def test_uses_min_interval_when_no_crawl_delay(self, tmp_path):
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 200
        resp.text = "User-agent: *\nAllow: /"
        client.get.return_value = resp

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            min_interval_s=5.0,
            sleep=lambda s: None,
        )
        interval = fetcher._interval_for("https://example.com/page")
        assert interval == 5.0

    def test_uses_crawl_delay_when_larger(self, tmp_path):
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 200
        resp.text = "User-agent: *\nCrawl-delay: 10\nAllow: /"
        client.get.return_value = resp

        fetcher = PoliteFetcher(
            cache_dir=tmp_path / "cache",
            client=client,
            min_interval_s=3.0,
            sleep=lambda s: None,
        )
        interval = fetcher._interval_for("https://example.com/page")
        assert interval == 10.0
