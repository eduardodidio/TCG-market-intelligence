"""Tests for metagame collector service (src/metagame/collector.py)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

from src.metagame.collector import _cached_resolver, collect_metagame
from src.metagame.sources.base import MetaCardEntry, MetaDeckEntry

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _card(name: str, qty: int = 1, set_code: str | None = None) -> MetaCardEntry:
    return MetaCardEntry(name=name, quantity=qty, set_code=set_code)


def _deck(
    source: str = "mtggoldfish",
    fmt: str = "commander",
    external_id: str = "deck1",
    cards: tuple[MetaCardEntry, ...] = (),
    rank: int = 1,
) -> MetaDeckEntry:
    return MetaDeckEntry(
        source=source,
        format=fmt,
        external_id=external_id,
        archetype="Aggro",
        rank=rank,
        meta_share_pct=Decimal("5.0"),
        deck_count=10,
        colors="WR",
        commander_name="Commander",
        source_url="https://example.com",
        event_date=date(2026, 1, 1),
        cards=cards,
    )


def _make_source(name: str = "test_source", decks: list[MetaDeckEntry] | None = None):
    source = MagicMock()
    source.name = name
    source.formats = ("commander",)
    source.fetch_top_decks.return_value = decks or []
    return source


def _make_repo():
    repo = MagicMock()
    repo.resolve_card_id.return_value = None
    repo.replace_snapshot.return_value = None
    return repo


# ---------------------------------------------------------------------------
# _cached_resolver
# ---------------------------------------------------------------------------


class TestCachedResolver:
    def test_caches_resolved_ids(self):
        repo = _make_repo()
        repo.resolve_card_id.return_value = 42

        resolve = _cached_resolver(repo, None)
        card = _card("Lightning Bolt")

        result1 = resolve(card)
        result2 = resolve(card)

        assert result1 == 42
        assert result2 == 42
        # Only called once due to caching
        assert repo.resolve_card_id.call_count == 1

    def test_uses_custom_resolver(self):
        repo = _make_repo()
        custom = MagicMock(return_value=99)

        resolve = _cached_resolver(repo, custom)
        card = _card("Sol Ring")
        result = resolve(card)

        assert result == 99
        custom.assert_called_once_with(card)
        repo.resolve_card_id.assert_not_called()

    def test_cache_key_includes_set_and_number(self):
        repo = _make_repo()
        repo.resolve_card_id.side_effect = lambda name, sc, cn: 1 if sc == "mh3" else 2

        resolve = _cached_resolver(repo, None)
        card_a = MetaCardEntry(name="Bolt", quantity=1, set_code="mh3", collector_number="1")
        card_b = MetaCardEntry(name="Bolt", quantity=1, set_code="fdn", collector_number="1")

        assert resolve(card_a) == 1
        assert resolve(card_b) == 2

    def test_none_results_are_cached(self):
        repo = _make_repo()
        repo.resolve_card_id.return_value = None

        resolve = _cached_resolver(repo, None)
        card = _card("Unknown Card")

        resolve(card)
        resolve(card)

        assert repo.resolve_card_id.call_count == 1


# ---------------------------------------------------------------------------
# collect_metagame
# ---------------------------------------------------------------------------


class TestCollectMetagame:
    def test_empty_formats(self):
        repo = _make_repo()
        stats = collect_metagame(repo, {}, [])
        assert stats.formats == 0
        assert stats.decks == 0
        assert stats.cards == 0

    def test_missing_source_recorded_as_error(self):
        repo = _make_repo()
        stats = collect_metagame(repo, {}, ["commander"])
        assert stats.formats == 0
        assert len(stats.errors) == 1
        assert "no source for commander" in stats.errors[0]

    def test_single_format_success(self):
        repo = _make_repo()
        repo.resolve_card_id.return_value = 42
        deck = _deck(cards=(_card("Sol Ring"), _card("Command Tower")))
        source = _make_source(decks=[deck])

        stats = collect_metagame(
            repo,
            {"commander": source},
            ["commander"],
            snapshot_date=date(2026, 6, 1),
        )
        assert stats.formats == 1
        assert stats.decks == 1
        assert stats.cards == 2
        assert stats.unresolved_cards == 0
        assert stats.errors == []
        repo.replace_snapshot.assert_called_once()

    def test_unresolved_cards_counted(self):
        repo = _make_repo()
        repo.resolve_card_id.return_value = None
        deck = _deck(cards=(_card("Sol Ring"), _card("Unknown")))
        source = _make_source(decks=[deck])

        stats = collect_metagame(repo, {"commander": source}, ["commander"])
        assert stats.unresolved_cards == 2

    def test_dry_run_skips_write(self):
        repo = _make_repo()
        deck = _deck(cards=(_card("Sol Ring"),))
        source = _make_source(decks=[deck])

        stats = collect_metagame(
            repo,
            {"commander": source},
            ["commander"],
            dry_run=True,
        )
        assert stats.formats == 1
        assert stats.decks == 1
        repo.replace_snapshot.assert_not_called()

    def test_limit_applied_to_decks(self):
        repo = _make_repo()
        decks = [_deck(external_id=f"d{i}") for i in range(10)]
        source = _make_source(decks=decks)

        stats = collect_metagame(
            repo,
            {"commander": source},
            ["commander"],
            limit=3,
        )
        assert stats.decks == 3
        source.fetch_top_decks.assert_called_once_with("commander", limit=3)

    def test_format_error_does_not_abort_others(self):
        repo = _make_repo()
        repo.resolve_card_id.return_value = 1

        source_ok = _make_source(name="ok", decks=[_deck(fmt="standard")])
        source_fail = _make_source(name="fail")
        source_fail.fetch_top_decks.side_effect = RuntimeError("network error")

        stats = collect_metagame(
            repo,
            {"commander": source_fail, "standard": source_ok},
            ["commander", "standard"],
        )
        assert stats.formats == 1
        assert len(stats.errors) == 1
        assert "commander" in stats.errors[0]

    def test_duplicate_formats_deduped(self):
        repo = _make_repo()
        source = _make_source(decks=[_deck()])

        collect_metagame(
            repo,
            {"commander": source},
            ["commander", "commander"],
        )
        assert source.fetch_top_decks.call_count == 1

    def test_custom_resolver(self):
        repo = _make_repo()
        custom_resolver = MagicMock(return_value=99)
        deck = _deck(cards=(_card("Sol Ring"),))
        source = _make_source(decks=[deck])

        stats = collect_metagame(
            repo,
            {"commander": source},
            ["commander"],
            resolver=custom_resolver,
        )
        assert stats.unresolved_cards == 0
        custom_resolver.assert_called()
        repo.resolve_card_id.assert_not_called()

    def test_snapshot_date_defaults_to_today(self):
        repo = _make_repo()
        deck = _deck(cards=())
        source = _make_source(decks=[deck])

        collect_metagame(repo, {"commander": source}, ["commander"])
        args = repo.replace_snapshot.call_args
        assert args[0][2] == date.today()

    def test_snapshot_date_custom(self):
        repo = _make_repo()
        deck = _deck(cards=())
        source = _make_source(decks=[deck])

        custom_date = date(2026, 3, 15)
        collect_metagame(
            repo,
            {"commander": source},
            ["commander"],
            snapshot_date=custom_date,
        )
        args = repo.replace_snapshot.call_args
        assert args[0][2] == custom_date
