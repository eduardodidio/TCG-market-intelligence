import { useTranslation } from "react-i18next";

interface DuelControlsProps {
  isYourTurn: boolean;
  phase: string;
  turn: number;
  gameOver: boolean;
  winner: number | null;
  playerLife: number;
  opponentLife: number;
  onEndTurn: () => void;
  onAttackAll: () => void;
  onConcede: () => void;
  onResolveCombat: () => void;
  hasCombat: boolean;
  aiRunning: boolean;
}

const PHASE_LABELS: Record<string, string> = {
  main1: "Main 1",
  combat_attackers: "Combat (Attackers)",
  combat_blockers: "Combat (Blockers)",
  combat_damage: "Combat (Damage)",
  main2: "Main 2",
  end: "End",
};

export default function DuelControls({
  isYourTurn,
  phase,
  turn,
  gameOver,
  winner,
  playerLife,
  opponentLife,
  onEndTurn,
  onAttackAll,
  onConcede,
  onResolveCombat,
  hasCombat,
  aiRunning,
}: DuelControlsProps) {
  const { t } = useTranslation();

  const phaseLabel = PHASE_LABELS[phase] || phase;

  return (
    <div
      className="bg-gray-900/80 backdrop-blur border-t border-gray-700 px-2 sm:px-4 py-2 flex items-center justify-between gap-2 fixed bottom-0 left-0 right-0 sm:relative z-40"
      data-testid="duel-controls"
    >
      {/* Turn indicator */}
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-1.5">
          <span
            className={`w-2 h-2 rounded-full ${
              gameOver
                ? "bg-gray-500"
                : isYourTurn
                  ? "bg-green-400 animate-pulse"
                  : "bg-red-400 animate-pulse"
            }`}
            data-testid="turn-indicator"
          />
          <span className="text-sm font-medium text-white" data-testid="turn-label">
            {gameOver
              ? winner === 0
                ? t("duel.youWin")
                : winner === 1
                  ? t("duel.youLose")
                  : t("duel.gameOver")
              : isYourTurn
                ? t("duel.yourTurn")
                : t("duel.opponentTurn")}
          </span>
        </div>
        <span className="text-xs text-gray-400">
          {t("duel.turnN", { n: turn })} | {phaseLabel}
        </span>
        <div className="flex items-center gap-2 ml-2">
          <span className="flex items-center gap-1 bg-green-900/60 px-2 py-0.5 rounded text-sm font-bold text-green-300" data-testid="player-life-badge">
            {playerLife}
          </span>
          <span className="text-gray-500 text-xs font-bold">vs</span>
          <span className="flex items-center gap-1 bg-red-900/60 px-2 py-0.5 rounded text-sm font-bold text-red-300" data-testid="opponent-life-badge">
            {opponentLife}
          </span>
        </div>
      </div>

      {/* Action buttons */}
      <div className="flex items-center gap-2">
        {hasCombat && (
          <button
            onClick={onResolveCombat}
            disabled={!isYourTurn || gameOver || aiRunning}
            className="min-h-[44px] min-w-[44px] px-3 py-2 sm:py-1.5 text-sm font-medium rounded-lg bg-orange-600 hover:bg-orange-500 text-white disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            data-testid="resolve-combat-btn"
          >
            {t("duel.resolveCombat")}
          </button>
        )}

        <button
          onClick={onAttackAll}
          disabled={!isYourTurn || gameOver || aiRunning}
          className="min-h-[44px] min-w-[44px] px-3 py-2 sm:py-1.5 text-sm font-medium rounded-lg bg-red-600 hover:bg-red-500 text-white disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          title="A"
          data-testid="attack-all-btn"
        >
          {t("duel.attackAll")}
          <span className="hidden sm:inline text-xs opacity-60 ml-1" data-testid="shortcut-hint">(A)</span>
        </button>

        <button
          onClick={onEndTurn}
          disabled={!isYourTurn || gameOver || aiRunning}
          className="min-h-[44px] min-w-[44px] px-3 py-2 sm:py-1.5 text-sm font-medium rounded-lg bg-green-600 hover:bg-green-500 text-white disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          title="E"
          data-testid="end-turn-btn"
        >
          {aiRunning ? t("duel.aiThinking") : t("duel.endTurn")}
          <span className="hidden sm:inline text-xs opacity-60 ml-1" data-testid="shortcut-hint">(E)</span>
        </button>

        <button
          onClick={onConcede}
          disabled={gameOver}
          className="min-h-[44px] min-w-[44px] px-3 py-2 sm:py-1.5 text-sm font-medium rounded-lg bg-gray-600 hover:bg-gray-500 text-white disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          title="C"
          data-testid="concede-btn"
        >
          {t("duel.concede")}
          <span className="hidden sm:inline text-xs opacity-60 ml-1" data-testid="shortcut-hint">(C)</span>
        </button>
      </div>
    </div>
  );
}
