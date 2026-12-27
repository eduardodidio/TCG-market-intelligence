"""Round-robin tournament engine for AI vs AI deck comparison.

Runs all pairwise matchups between 2-4 decks, alternating who goes first,
and aggregates results into standings sorted by win rate.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class MatchupResult:
    """Result of a single matchup (multiple games between two decks)."""

    deck_a_idx: int
    deck_b_idx: int
    wins_a: int
    wins_b: int
    games_played: int
    avg_turns: float


@dataclass
class TournamentStanding:
    """Aggregated standing for a single deck across all matchups."""

    deck_idx: int
    deck_name: str
    wins: int
    losses: int
    win_rate: float
    avg_kill_turn: float


@dataclass
class TournamentResult:
    """Full tournament results."""

    deck_names: list[str]
    matchups: list[MatchupResult]
    standings: list[TournamentStanding]
    total_games: int


# ---------------------------------------------------------------------------
# Tournament runner
# ---------------------------------------------------------------------------


def _run_single_duel(
    deck_a: dict[str, Any],
    deck_b: dict[str, Any],
    max_turns: int,
    difficulty: str,
) -> dict[str, Any]:
    """Run a single AI duel, importing arena.run_ai_duel.

    Returns a dict with keys: winner (0|1|None), turns_played.
    Falls back to a stub if arena.py is not yet available.
    """
    try:
        from src.decks.arena import run_ai_duel

        result = run_ai_duel(
            deck_a=deck_a["cards"],
            deck_b=deck_b["cards"],
            commander_a=deck_a.get("commander_name"),
            commander_b=deck_b.get("commander_name"),
            max_turns=max_turns,
            difficulty=difficulty,
        )
        return {
            "winner": result.winner,
            "turns_played": result.turns,
        }
    except ImportError:
        # arena.py not yet created by T06 — return draw
        return {"winner": None, "turns_played": max_turns}


def run_tournament(
    decks: list[dict[str, Any]],
    games_per_matchup: int = 5,
    max_turns: int = 30,
    difficulty: str = "basic",
) -> TournamentResult:
    """Run a round-robin tournament between 2-4 decks.

    For each pairing, runs ``games_per_matchup`` AI duels, alternating who
    goes first (odd games = A first, even games = B first).

    Returns a :class:`TournamentResult` with matchups and standings sorted
    by win rate descending.
    """
    n = len(decks)
    if n < 2:
        raise ValueError("Tournament requires at least 2 decks")
    if n > 4:
        raise ValueError("Tournament supports at most 4 decks")

    deck_names = [d.get("deck_name") or f"Deck {i}" for i, d in enumerate(decks)]

    # Per-deck accumulators
    wins_by_deck: dict[int, int] = {i: 0 for i in range(n)}
    losses_by_deck: dict[int, int] = {i: 0 for i in range(n)}
    kill_turns_by_deck: dict[int, list[float]] = {i: [] for i in range(n)}

    matchups: list[MatchupResult] = []
    total_games = 0

    for idx_a, idx_b in itertools.combinations(range(n), 2):
        wins_a = 0
        wins_b = 0
        turn_totals: list[float] = []

        for game_num in range(games_per_matchup):
            # Alternate who goes first: odd games (0,2,4) = A first,
            # even games (1,3) = B first (swap decks)
            if game_num % 2 == 0:
                first_deck = decks[idx_a]
                second_deck = decks[idx_b]
                a_is_player_0 = True
            else:
                first_deck = decks[idx_b]
                second_deck = decks[idx_a]
                a_is_player_0 = False

            result = _run_single_duel(first_deck, second_deck, max_turns, difficulty)
            turns = result.get("turns_played", max_turns)
            turn_totals.append(float(turns))

            raw_winner = result.get("winner")
            if raw_winner is not None:
                # Map back to idx_a / idx_b
                if a_is_player_0:
                    if raw_winner == 0:
                        wins_a += 1
                    else:
                        wins_b += 1
                else:
                    if raw_winner == 0:
                        wins_b += 1
                    else:
                        wins_a += 1

            total_games += 1

        games_played = games_per_matchup
        avg_turns = sum(turn_totals) / len(turn_totals) if turn_totals else 0.0

        matchups.append(
            MatchupResult(
                deck_a_idx=idx_a,
                deck_b_idx=idx_b,
                wins_a=wins_a,
                wins_b=wins_b,
                games_played=games_played,
                avg_turns=round(avg_turns, 1),
            )
        )

        # Accumulate standings
        wins_by_deck[idx_a] += wins_a
        wins_by_deck[idx_b] += wins_b
        losses_by_deck[idx_a] += wins_b
        losses_by_deck[idx_b] += wins_a

        # Track kill turns for winning games
        if wins_a > 0:
            kill_turns_by_deck[idx_a].append(avg_turns)
        if wins_b > 0:
            kill_turns_by_deck[idx_b].append(avg_turns)

    # Build standings sorted by win_rate descending
    standings: list[TournamentStanding] = []
    for i in range(n):
        total = wins_by_deck[i] + losses_by_deck[i]
        win_rate = wins_by_deck[i] / total if total > 0 else 0.0
        kt_list = kill_turns_by_deck[i]
        avg_kill = sum(kt_list) / len(kt_list) if kt_list else 0.0

        standings.append(
            TournamentStanding(
                deck_idx=i,
                deck_name=deck_names[i],
                wins=wins_by_deck[i],
                losses=losses_by_deck[i],
                win_rate=round(win_rate, 4),
                avg_kill_turn=round(avg_kill, 1),
            )
        )

    standings.sort(key=lambda s: s.win_rate, reverse=True)

    return TournamentResult(
        deck_names=deck_names,
        matchups=matchups,
        standings=standings,
        total_games=total_games,
    )
