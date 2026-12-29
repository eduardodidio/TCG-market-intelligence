import { useCallback, useState } from "react";
import { apiGet, apiPost } from "./client";
import { useApi } from "../hooks/useApi";
import type { CardInstance, ActionRecord, AIDecision } from "./goldfishLive";

// Re-export types used by duel components
export type { CardInstance, ActionRecord, AIDecision };

export interface DuelPlayerState {
  life: number;
  poison: number;
  hand_count: number;
  hand: CardInstance[] | null; // null for opponent (hidden)
  battlefield: CardInstance[];
  graveyard: CardInstance[];
  command_zone: CardInstance[];
  library_count: number;
  mana_pool?: ManaPool;
}

export interface CombatState {
  attackers: string[];
  blockers: Record<string, string[]>;
  damage_dealt: boolean;
}

export interface ManaPool {
  W: number;
  U: number;
  B: number;
  R: number;
  G: number;
  C: number;
}

export interface StackItem {
  item_id: string;
  item_type: string;
  card_name: string;
  controller: number;
  targets: string[];
  is_counterable: boolean;
  mana_cost_str: string | null;
  details: string;
}

export interface StackState {
  items: StackItem[];
  priority_player: number;
  is_empty: boolean;
}

export interface DuelState {
  session_id: string;
  turn: number;
  active_player: number;
  phase: string;
  game_over: boolean;
  winner: number | null;
  players: DuelPlayerState[];
  combat: CombatState | null;
  action_log: ActionRecord[];
  mana_enabled?: boolean;
  stack?: StackState;
}

interface DuelStartResponse {
  session_id: string;
  state: DuelState;
  player_names: string[];
}

export interface DuelTurnResult {
  ai_decisions: AIDecision[];
  combat_results: string[];
  state: DuelState;
}

// --- Replay types ---

export interface ReplayMeta {
  session_id: string;
  total_frames: number;
  total_turns: number;
  deck_names: string[];
  winner: number | null;
}

export interface ReplayFrame {
  frame_id: number;
  turn: number;
  phase: string;
  active_player: number;
  action: Record<string, unknown> | null;
  ai_decision: Record<string, unknown> | null;
  state: DuelState;
}

export interface ReplaySummaryEntry {
  frame_id: number;
  turn: number;
  phase: string;
  action_type: string;
  card_name: string | null;
  description: string;
}

const BASE = "/api/v1/duel";

// --- Replay API functions (stateless, no hook needed) ---

export async function getReplay(sessionId: string): Promise<ReplayMeta | null> {
  const res = await apiGet<ReplayMeta>(`${BASE}/${sessionId}/replay`);
  return res.data ?? null;
}

export async function getReplayFrame(sessionId: string, frameId: number): Promise<ReplayFrame | null> {
  const res = await apiGet<ReplayFrame>(`${BASE}/${sessionId}/replay/${frameId}`);
  return res.data ?? null;
}

export async function getReplaySummary(sessionId: string): Promise<ReplaySummaryEntry[] | null> {
  const res = await apiGet<ReplaySummaryEntry[]>(`${BASE}/${sessionId}/replay/summary`);
  return res.data ?? null;
}

export function useDuel() {
  const [state, setState] = useState<DuelState | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [playerNames, setPlayerNames] = useState<string[]>(["Human", "AI"]);

  const startDuel = useCallback(
    async (deckIdA: number, deckIdB: number, difficulty?: string) => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiPost<DuelStartResponse>(`${BASE}/start`, {
          deck_id_a: deckIdA,
          deck_id_b: deckIdB,
          ai_difficulty: difficulty || "basic",
        });
        if (res.errors.length > 0) {
          setError(res.errors.map((e) => e.message).join("; "));
          return null;
        }
        if (res.data) {
          setState(res.data.state);
          setPlayerNames(res.data.player_names);
          return res.data.session_id;
        }
        return null;
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Failed to start duel");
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
      action: string,
      cardId?: string,
      targetZone?: string,
    ) => {
      try {
        const res = await apiPost<DuelState>(`${BASE}/${sessionId}/action`, {
          action,
          card_id: cardId,
          target_zone: targetZone,
        });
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

  const declareAttackers = useCallback(
    async (sessionId: string, attackerIds: string[]) => {
      try {
        const res = await apiPost<DuelState>(
          `${BASE}/${sessionId}/declare-attackers`,
          { attacker_ids: attackerIds },
        );
        if (res.errors.length > 0) {
          setError(res.errors.map((e) => e.message).join("; "));
          return false;
        }
        if (res.data) setState(res.data);
        return true;
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Declare attackers failed");
        return false;
      }
    },
    [],
  );

  const resolveCombat = useCallback(async (sessionId: string) => {
    try {
      const res = await apiPost<DuelState>(
        `${BASE}/${sessionId}/resolve-combat`,
        {},
      );
      if (res.errors.length > 0) {
        setError(res.errors.map((e) => e.message).join("; "));
        return false;
      }
      if (res.data) setState(res.data);
      return true;
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Resolve combat failed");
      return false;
    }
  }, []);

  const endTurn = useCallback(
    async (
      sessionId: string,
    ): Promise<DuelTurnResult | null> => {
      try {
        const res = await apiPost<DuelTurnResult>(
          `${BASE}/${sessionId}/end-turn`,
          {},
        );
        if (res.errors.length > 0) {
          setError(res.errors.map((e) => e.message).join("; "));
          return null;
        }
        if (res.data) {
          setState(res.data.state);
          return res.data;
        }
        return null;
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "End turn failed");
        return null;
      }
    },
    [],
  );

  const concede = useCallback(async (sessionId: string) => {
    try {
      const res = await apiPost<DuelState>(
        `${BASE}/${sessionId}/concede`,
        {},
      );
      if (res.errors.length > 0) {
        setError(res.errors.map((e) => e.message).join("; "));
        return false;
      }
      if (res.data) setState(res.data);
      return true;
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Concede failed");
      return false;
    }
  }, []);

  const getState = useCallback(async (sessionId: string) => {
    try {
      const res = await apiGet<DuelState>(`${BASE}/${sessionId}/state`);
      if (res.data) setState(res.data);
      return res.data;
    } catch {
      return null;
    }
  }, []);

  return {
    state,
    loading,
    error,
    playerNames,
    startDuel,
    doAction,
    declareAttackers,
    resolveCombat,
    endTurn,
    concede,
    getState,
  };
}

// --- Leaderboard & History types ---

export interface LeaderboardEntry {
  rank: number;
  deck_id: number | null;
  deck_name: string;
  wins: number;
  losses: number;
  win_rate: number;
}

export interface GameResult {
  id: number;
  game_type: string;
  deck_a_name: string;
  deck_b_name: string | null;
  winner_idx: number | null;
  kill_method: string | null;
  total_turns: number;
  difficulty: string;
  played_at: string;
}

// --- Leaderboard & History hooks ---

export function useLeaderboard(limit = 20) {
  return useApi<LeaderboardEntry[]>(
    (signal) => apiGet<LeaderboardEntry[]>(`${BASE}/leaderboard`, { limit: String(limit) }, { signal }),
    [limit],
  );
}

export function useGameHistory(limit = 20) {
  return useApi<GameResult[]>(
    (signal) => apiGet<GameResult[]>(`${BASE}/history`, { limit: String(limit) }, { signal }),
    [limit],
  );
}

// --- Matchup types ---

export interface MatchupCell {
  deck_a_name: string;
  deck_b_name: string;
  wins_a: number;
  wins_b: number;
  games: number;
  win_rate_a: number;
}

export interface DeckMetaScore {
  deck_name: string;
  deck_id: number | null;
  total_wins: number;
  total_losses: number;
  total_games: number;
  win_rate: number;
  unique_opponents_beaten: number;
  meta_score: number;
}

export interface MatchupMatrixData {
  deck_names: string[];
  cells: MatchupCell[];
  meta_scores: DeckMetaScore[];
}

export interface WinRateTrend {
  deck_name: string;
  periods: string[];
  win_rates: number[];
  game_counts: number[];
}

// --- Matchup hooks ---

export function useMatchupMatrix(minGames = 2) {
  return useApi<MatchupMatrixData>(
    (signal) => apiGet<MatchupMatrixData>(
      `${BASE}/matchups`,
      { min_games: String(minGames) },
      { signal },
    ),
    [minGames],
  );
}

export function useMetaReport(minGames = 3) {
  return useApi<{ meta_scores: DeckMetaScore[] }>(
    (signal) => apiGet<{ meta_scores: DeckMetaScore[] }>(
      `${BASE}/meta-report`,
      { min_games: String(minGames) },
      { signal },
    ),
    [minGames],
  );
}

export function useWinRateTrend(
  deckName: string,
  periodDays = 7,
) {
  return useApi<WinRateTrend>(
    (signal) => apiGet<WinRateTrend>(
      `${BASE}/matchups/${encodeURIComponent(deckName)}/trend`,
      { period_days: String(periodDays) },
      { signal },
    ),
    [deckName, periodDays],
  );
}

// --- Mana / Stack / Attachment API functions ---

export async function tapForMana(
  sessionId: string,
  cardId: string,
  colorChoice?: string,
) {
  return apiPost(`${BASE}/${sessionId}/tap-mana`, {
    card_id: cardId,
    color_choice: colorChoice,
  });
}

export async function passPriority(sessionId: string) {
  return apiPost(`${BASE}/${sessionId}/pass-priority`, {});
}

export async function respondOnStack(
  sessionId: string,
  cardId: string,
  targets?: string[],
) {
  return apiPost(`${BASE}/${sessionId}/respond`, {
    card_id: cardId,
    targets: targets || [],
  });
}

export async function attachPermanent(
  sessionId: string,
  sourceId: string,
  targetId: string,
) {
  return apiPost(`${BASE}/${sessionId}/attach`, {
    source_id: sourceId,
    target_id: targetId,
  });
}

// --- F221: Streaming AI vs AI ---

export interface StreamAttackerInfo {
  name: string;
  power: number;
  toughness: number;
  keywords?: string[];
}

export interface StreamBlockAssignment {
  attacker: string;
  blockers: string[];
}

export interface StreamEvent {
  type:
    | "start"
    | "hand"
    | "turn_start"
    | "action"
    | "combat"
    | "blocks"
    | "life_update"
    | "end";
  turn?: number;
  player?: string;
  action?: string;
  card?: string;
  reasoning?: string;
  attackers?: StreamAttackerInfo[];
  assignments?: StreamBlockAssignment[];
  life?: Record<string, number>;
  damage?: Record<string, number>;
  deck_names?: string[];
  max_turns?: number;
  difficulty?: string;
  winner?: string;
  winner_idx?: number;
  turns?: number;
  final_life?: number[];
  kill_method?: string;
  cards?: string[];
  count?: number;
  hand_size?: number;
  board_size?: number;
  library_size?: number;
}

// --- F219: Action Log Export + Bug Reporting ---

export interface ActionLogExport {
  session_id: string;
  game_type: string;
  deck_names: string[];
  total_actions: number;
  actions: ActionRecord[];
}

export interface BugReport {
  id: number;
  session_id: string;
  game_type: string;
  description: string;
  step_index: number | null;
  step_description: string | null;
  deck_a_name: string | null;
  deck_b_name: string | null;
  status: string;
  created_at: string;
  action_count: number;
}

export interface BugReportDetail extends BugReport {
  action_log: Record<string, unknown>[];
}

export async function getFullActionLog(sessionId: string): Promise<ActionLogExport | null> {
  const res = await apiGet<ActionLogExport>(`${BASE}/${sessionId}/action-log`);
  return res.data ?? null;
}

export async function submitBugReport(
  sessionId: string,
  description: string,
  stepIndex?: number,
  stepDescription?: string,
) {
  return apiPost<BugReport>(`${BASE}/${sessionId}/bug-report`, {
    description,
    step_index: stepIndex ?? null,
    step_description: stepDescription ?? null,
  });
}

export async function getBugReports(status?: string, limit = 50) {
  const params: Record<string, string> = { limit: String(limit) };
  if (status) params.status = status;
  return apiGet<BugReport[]>(`${BASE}/admin/bug-reports`, params);
}

export async function getBugReportDetail(reportId: number) {
  return apiGet<BugReportDetail>(`${BASE}/admin/bug-reports/${reportId}`);
}
