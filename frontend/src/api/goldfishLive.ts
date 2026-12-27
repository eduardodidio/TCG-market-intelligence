import { useCallback, useState } from "react";
import { apiGet, apiPost, apiDelete } from "./client";

export interface CardInstance {
  instance_id: string;
  name: string;
  mana_cost: string | null;
  type_line: string | null;
  power: string | null;
  toughness: string | null;
  image_uri: string | null;
  cmc: number;
  is_land: boolean;
  is_commander: boolean;
  tapped: boolean;
  face_down: boolean;
  counters: Record<string, number>;
  attached_to: string | null;
  keywords?: string[];
}

export interface PlayerState {
  life: number;
  poison: number;
  mana_pool: Record<string, number>;
  energy: number;
  library_count: number;
  hand: CardInstance[];
  battlefield: CardInstance[];
  graveyard: CardInstance[];
  exile: CardInstance[];
  command_zone: CardInstance[];
}

export interface ActionRecord {
  action_type: string;
  player: number;
  card_name: string | null;
  card_id: string | null;
  source_zone: string | null;
  target_zone: string | null;
  details: string;
  turn: number;
  phase: string;
}

export interface GameState {
  session_id: string;
  deck_name: string;
  turn: number;
  active_player: number;
  phase: string;
  game_over: boolean;
  winner: number | null;
  can_undo: boolean;
  can_redo: boolean;
  players: PlayerState[];
  action_log: ActionRecord[];
}

interface StartResponse {
  session_id: string;
  state: GameState;
}

export interface AIDecision {
  action: string;
  card_id: string | null;
  card_name: string | null;
  target_zone: string | null;
  reasoning: string;
  priority: number;
}

export interface AITurnResult {
  turn: number;
  decisions: AIDecision[];
  state: GameState;
}

export interface AIGoldfishTurnPlan {
  turn: number;
  phase: string;
  decisions: AIDecision[];
}

export interface AIGoldfishResponse {
  session_id: string;
  turns_played: AIGoldfishTurnPlan[];
  final_state: GameState;
}

const BASE = "/api/v1/goldfish-live";

export function useGoldfishLive() {
  const [state, setState] = useState<GameState | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const startGame = useCallback(
    async (params: {
      deck_id?: number;
      deck_text?: string;
      deck_name?: string;
      commander_name?: string;
      life?: number;
    }) => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiPost<StartResponse>(`${BASE}/start`, params);
        if (res.errors.length > 0) {
          setError(res.errors.map((e) => e.message).join("; "));
          return null;
        }
        if (res.data) {
          setState(res.data.state);
          return res.data.session_id;
        }
        return null;
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Failed to start game");
        return null;
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  const doAction = useCallback(
    async (
      sessionId: string,
      action: {
        action: string;
        card_id?: string;
        target_zone?: string;
        amount?: number;
        counter_type?: string;
        put_back_ids?: string[];
      },
    ) => {
      try {
        const res = await apiPost<GameState>(
          `${BASE}/${sessionId}/action`,
          action,
        );
        if (res.errors.length > 0) {
          setError(res.errors.map((e) => e.message).join("; "));
          return false;
        }
        if (res.data) setState(res.data);
        return true;
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Action failed");
        return false;
      }
    },
    [],
  );

  const undo = useCallback(async (sessionId: string) => {
    try {
      const res = await apiPost<GameState>(`${BASE}/${sessionId}/undo`, {});
      if (res.data) setState(res.data);
    } catch {
      /* ignore */
    }
  }, []);

  const redo = useCallback(async (sessionId: string) => {
    try {
      const res = await apiPost<GameState>(`${BASE}/${sessionId}/redo`, {});
      if (res.data) setState(res.data);
    } catch {
      /* ignore */
    }
  }, []);

  const refreshState = useCallback(async (sessionId: string) => {
    try {
      const res = await apiGet<GameState>(`${BASE}/${sessionId}/state`);
      if (res.data) setState(res.data);
    } catch {
      /* ignore */
    }
  }, []);

  const browseLibrary = useCallback(
    async (sessionId: string): Promise<Record<string, unknown>[]> => {
      try {
        const res = await apiGet<{ cards: Record<string, unknown>[]; total: number }>(
          `${BASE}/${sessionId}/library`,
        );
        return res.data?.cards || [];
      } catch {
        return [];
      }
    },
    [],
  );

  const aiTurn = useCallback(async (sessionId: string): Promise<AITurnResult | null> => {
    try {
      const res = await apiPost<AITurnResult>(`${BASE}/${sessionId}/ai-turn`, {});
      if (res.data) {
        setState(res.data.state);
        return res.data;
      }
      return null;
    } catch {
      return null;
    }
  }, []);

  const aiGoldfish = useCallback(
    async (sessionId: string, turns = 10): Promise<AIGoldfishResponse | null> => {
      try {
        const res = await apiPost<AIGoldfishResponse>(
          `${BASE}/${sessionId}/ai-goldfish`,
          { turns },
        );
        if (res.data) {
          setState(res.data.final_state);
          return res.data;
        }
        return null;
      } catch {
        return null;
      }
    },
    [],
  );

  const endSession = useCallback(async (sessionId: string) => {
    try {
      await apiDelete(`${BASE}/${sessionId}`);
      setState(null);
    } catch {
      /* ignore */
    }
  }, []);

  return {
    state,
    loading,
    error,
    startGame,
    doAction,
    undo,
    redo,
    refreshState,
    browseLibrary,
    aiTurn,
    aiGoldfish,
    endSession,
  };
}
