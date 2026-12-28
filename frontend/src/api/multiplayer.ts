import { useCallback, useState } from "react";
import { apiPost } from "./client";
import type { PlayByPlayEntry } from "./arena";

// Re-export for convenience
export type { PlayByPlayEntry };

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface MultiplayerResult {
  winner: number;
  winner_deck: string;
  num_players: number;
  total_turns: number;
  elimination_order: number[];
  final_life: number[];
  kill_methods: (string | null)[];
  play_by_play: PlayByPlayEntry[];
}

export interface MultiplayerRequest {
  deck_ids: number[];
  max_turns?: number;
  difficulty?: string;
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

const BASE = "/api/v1/duel";

export function useMultiplayer() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<MultiplayerResult | null>(null);

  const run = useCallback(
    async (req: MultiplayerRequest): Promise<MultiplayerResult | null> => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiPost<MultiplayerResult>(
          `${BASE}/multiplayer`,
          req,
          { timeoutMs: 120_000 },
        );
        if (res.errors.length > 0) {
          setError(res.errors.map((e) => e.message).join("; "));
          return null;
        }
        const data = res.data ?? null;
        setResult(data);
        return data;
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Multiplayer game failed");
        return null;
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  const reset = useCallback(() => {
    setResult(null);
    setError(null);
  }, []);

  return { loading, error, result, run, reset };
}
