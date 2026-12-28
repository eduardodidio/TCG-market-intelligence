"""Matchup analytics for deck-vs-deck win rates.

Pure analytical module — reads game results, computes statistics.
No new DB tables needed.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass
class MatchupCell:
    """Win/loss record for deck A vs deck B."""

    deck_a_name: str
    deck_b_name: str
    wins_a: int = 0
    wins_b: int = 0
    games: int = 0
    win_rate_a: float = 0.0


@dataclass
class DeckMetaScore:
    """Meta positioning score for a single deck."""

    deck_name: str
    deck_id: int | None = None
    total_wins: int = 0
    total_losses: int = 0
    total_games: int = 0
    win_rate: float = 0.0
    unique_opponents_beaten: int = 0
    meta_score: float = 0.0


@dataclass
class MatchupMatrix:
    """Full matchup matrix for all decks."""

    deck_names: list[str] = field(default_factory=list)
    cells: list[MatchupCell] = field(default_factory=list)
    meta_scores: list[DeckMetaScore] = field(default_factory=list)


@dataclass
class WinRateTrend:
    """Win rate over time for a deck."""

    deck_name: str
    periods: list[str] = field(default_factory=list)
    win_rates: list[float] = field(default_factory=list)
    game_counts: list[int] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_VALID_GAME_TYPES = {"duel", "ai_vs_ai", "tournament", "multiplayer"}


def _normalize_name(name: str | None) -> str:
    return (name or "Unknown").strip().lower()


def _make_pair(a: str, b: str) -> tuple[str, str]:
    """Normalize pair order alphabetically."""
    return (a, b) if a <= b else (b, a)


def _get_played_at(result: object) -> datetime | None:
    """Extract played_at from a GameResultRow."""
    val = getattr(result, "played_at", None)
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val)
        except ValueError:
            return None
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_matchup_matrix(
    game_results: list,
    min_games: int = 2,
) -> MatchupMatrix:
    """Build a deck-vs-deck win matrix from game results.

    Filters out goldfish games. Groups by normalized deck pair.
    """
    # Accumulate per-pair stats
    pair_stats: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"wins_a": 0, "wins_b": 0, "games": 0}
    )
    # Per-deck stats for meta scores
    deck_wins: dict[str, int] = defaultdict(int)
    deck_losses: dict[str, int] = defaultdict(int)
    deck_opponents_beaten: dict[str, set[str]] = defaultdict(set)
    all_deck_names: set[str] = set()

    for r in game_results:
        game_type = getattr(r, "game_type", "")
        if game_type not in _VALID_GAME_TYPES:
            continue

        name_a = _normalize_name(getattr(r, "deck_a_name", None))
        name_b = _normalize_name(getattr(r, "deck_b_name", None))
        winner_idx = getattr(r, "winner_idx", None)

        if name_a == "unknown" or name_b == "unknown":
            continue

        all_deck_names.add(name_a)
        all_deck_names.add(name_b)

        pair = _make_pair(name_a, name_b)
        pair_stats[pair]["games"] += 1

        if winner_idx is not None:
            # Determine which deck in the pair won
            winning_name = name_a if winner_idx == 0 else name_b
            losing_name = name_b if winner_idx == 0 else name_a

            if winning_name == pair[0]:
                pair_stats[pair]["wins_a"] += 1
            else:
                pair_stats[pair]["wins_b"] += 1

            deck_wins[winning_name] += 1
            deck_losses[losing_name] += 1
            deck_opponents_beaten[winning_name].add(losing_name)

    # Build cells (filter by min_games)
    cells: list[MatchupCell] = []
    for (a, b), stats in pair_stats.items():
        if stats["games"] < min_games:
            continue
        total = stats["games"]
        win_rate = stats["wins_a"] / total if total > 0 else 0.0
        cells.append(
            MatchupCell(
                deck_a_name=a,
                deck_b_name=b,
                wins_a=stats["wins_a"],
                wins_b=stats["wins_b"],
                games=total,
                win_rate_a=round(win_rate, 4),
            )
        )

    # Build meta scores
    meta_scores: list[DeckMetaScore] = []
    for name in sorted(all_deck_names):
        wins = deck_wins.get(name, 0)
        losses = deck_losses.get(name, 0)
        total = wins + losses
        win_rate = wins / total if total > 0 else 0.0
        unique_beaten = len(deck_opponents_beaten.get(name, set()))
        # meta_score = win_rate * log2(unique_opponents_beaten + 1)
        ms = win_rate * math.log2(unique_beaten + 1) if unique_beaten > 0 else 0.0
        meta_scores.append(
            DeckMetaScore(
                deck_name=name,
                total_wins=wins,
                total_losses=losses,
                total_games=total,
                win_rate=round(win_rate, 4),
                unique_opponents_beaten=unique_beaten,
                meta_score=round(ms, 4),
            )
        )

    meta_scores.sort(key=lambda s: s.meta_score, reverse=True)

    return MatchupMatrix(
        deck_names=sorted(all_deck_names),
        cells=cells,
        meta_scores=meta_scores,
    )


def calculate_win_rate_trends(
    game_results: list,
    deck_name: str,
    period_days: int = 7,
) -> WinRateTrend:
    """Calculate win rate trend over time for a specific deck."""
    target = _normalize_name(deck_name)

    # Collect games involving this deck, with timestamps
    games: list[tuple[datetime, bool]] = []  # (date, won)

    for r in game_results:
        game_type = getattr(r, "game_type", "")
        if game_type not in _VALID_GAME_TYPES:
            continue

        name_a = _normalize_name(getattr(r, "deck_a_name", None))
        name_b = _normalize_name(getattr(r, "deck_b_name", None))
        winner_idx = getattr(r, "winner_idx", None)

        if target not in (name_a, name_b):
            continue

        played_at = _get_played_at(r)
        if played_at is None:
            continue

        if winner_idx is not None:
            winning_name = name_a if winner_idx == 0 else name_b
            games.append((played_at, winning_name == target))
        else:
            games.append((played_at, False))

    if not games:
        return WinRateTrend(deck_name=deck_name)

    games.sort(key=lambda g: g[0])

    # Group into periods
    start = games[0][0]
    end = games[-1][0]
    delta = timedelta(days=period_days)

    periods: list[str] = []
    win_rates: list[float] = []
    game_counts: list[int] = []

    period_start = start
    while period_start <= end:
        period_end = period_start + delta
        period_games = [g for g in games if period_start <= g[0] < period_end]

        if period_games:
            wins = sum(1 for _, won in period_games if won)
            total = len(period_games)
            periods.append(period_start.strftime("%Y-%m-%d"))
            win_rates.append(round(wins / total, 4) if total > 0 else 0.0)
            game_counts.append(total)

        period_start = period_end

    return WinRateTrend(
        deck_name=deck_name,
        periods=periods,
        win_rates=win_rates,
        game_counts=game_counts,
    )


def get_meta_report(
    game_results: list,
    min_games: int = 3,
) -> list[DeckMetaScore]:
    """Get meta positioning report — decks sorted by meta_score.

    meta_score = win_rate * log2(unique_opponents_beaten + 1)
    """
    matrix = build_matchup_matrix(game_results, min_games=1)

    # Filter by min_games
    return [s for s in matrix.meta_scores if s.total_games >= min_games]
