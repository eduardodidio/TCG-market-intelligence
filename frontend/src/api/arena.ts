import { useCallback, useState } from "react";
import { apiPost } from "./client";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface PlayByPlayEntry {
  turn: number;
  player: number;
  player_name: string;
  phase: string;
  description: string;
}

export interface AIvsAIResult {
  winner: number;
  winner_deck: string;
  turns: number;
  kill_method: string;
  final_life: number[];
  play_by_play: PlayByPlayEntry[];
}

export interface MatchupResult {
  deck_a_idx: number;
  deck_b_idx: number;
  wins_a: number;
  wins_b: number;
  games_played: number;
  avg_turns: number;
}

export interface TournamentStanding {
  deck_idx: number;
  deck_name: string;
  wins: number;
  losses: number;
  win_rate: number;
  avg_kill_turn: number;
}

export interface TournamentResult {
  deck_names: string[];
  matchups: MatchupResult[];
  standings: TournamentStanding[];
  total_games: number;
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

const BASE = "/api/v1/duel";

export function useArena() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runAIvsAI = useCallback(
    async (
      deckIdA: number,
      deckIdB: number,
      maxTurns?: number,
    ): Promise<AIvsAIResult | null> => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiPost<AIvsAIResult>(
          `${BASE}/ai-vs-ai`,
          {
            deck_id_a: deckIdA,
            deck_id_b: deckIdB,
            max_turns: maxTurns ?? 30,
          },
          { timeoutMs: 60_000 },
        );
        if (res.errors.length > 0) {
          setError(res.errors.map((e) => e.message).join("; "));
          return null;
        }
        return res.data ?? null;
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "AI vs AI failed");
        return null;
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  const runTournament = useCallback(
    async (
      deckIds: number[],
      gamesPerMatchup?: number,
    ): Promise<TournamentResult | null> => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiPost<TournamentResult>(
          `${BASE}/tournament`,
          {
            deck_ids: deckIds,
            games_per_matchup: gamesPerMatchup ?? 5,
          },
          { timeoutMs: 120_000 },
        );
        if (res.errors.length > 0) {
          setError(res.errors.map((e) => e.message).join("; "));
          return null;
        }
        return res.data ?? null;
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Tournament failed");
        return null;
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  return { loading, error, runAIvsAI, runTournament };
}
