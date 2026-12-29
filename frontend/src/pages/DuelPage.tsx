import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useDuel, passPriority, getFullActionLog, submitBugReport } from "../api/duel";
import type { AIDecision, CardInstance } from "../api/duel";
import BugReportModal from "../components/goldfish/BugReportModal";
import CardToken from "../components/goldfish/CardToken";
import AnimatedCard, { AnimatePresence } from "../components/goldfish/AnimatedCard";
import PlaymatZone from "../components/goldfish/PlaymatZone";
import DeckSelector from "../components/goldfish/DeckSelector";
import ActionLog from "../components/goldfish/ActionLog";
import OpponentBoard from "../components/goldfish/OpponentBoard";
import CombatZone from "../components/goldfish/CombatZone";
import DuelControls from "../components/goldfish/DuelControls";
import DuelAuditPanel from "../components/goldfish/DuelAuditPanel";
import ManaPoolDisplay from "../components/goldfish/ManaPoolDisplay";
import PhaseIndicator from "../components/goldfish/PhaseIndicator";
import StackDisplay from "../components/goldfish/StackDisplay";

interface AuditEntry {
  turn: number;
  decisions: AIDecision[];
  combatResults: string[];
}

type DeckSelectorStep = "pick-yours" | "pick-opponent" | null;

export default function DuelPage() {
  const navigate = useNavigate();
  const { t } = useTranslation();
  const {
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
  } = useDuel();

  const [sessionId, setSessionId] = useState<string | null>(
    state?.session_id ?? null,
  );
  const [selectorStep, setSelectorStep] = useState<DeckSelectorStep>(
    state ? null : "pick-yours",
  );
  const [yourDeckId, setYourDeckId] = useState<number | null>(null);
  const [showLog, setShowLog] = useState(true);
  const [showAudit, setShowAudit] = useState(false);
  const [auditEntries, setAuditEntries] = useState<AuditEntry[]>([]);
  const [aiRunning, setAiRunning] = useState(false);
  const [showBugReport, setShowBugReport] = useState(false);

  const player = state?.players[0];
  const opponent = state?.players[1];
  const isYourTurn = state ? state.active_player === 0 : false;

  // Keyboard shortcuts
  useEffect(() => {
    if (!sessionId) return;
    const handler = (e: KeyboardEvent) => {
      if (
        (e.target as HTMLElement).tagName === "INPUT" ||
        (e.target as HTMLElement).tagName === "TEXTAREA"
      )
        return;

      switch (e.key.toLowerCase()) {
        case "e":
          if (isYourTurn && !state?.game_over) handleEndTurn();
          break;
        case "a":
          if (isYourTurn && !state?.game_over) handleAttackAll();
          break;
        case "c":
          if (!state?.game_over) handleConcede();
          break;
        case "l":
          setShowLog((v) => !v);
          break;
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, isYourTurn, state?.game_over]);

  // Step 1: Pick your deck
  const handleSelectYourDeck = useCallback(
    (_deckId: number, _name: string) => {
      setYourDeckId(_deckId);
      setSelectorStep("pick-opponent");
    },
    [],
  );

  // Step 2: Pick opponent deck and start
  const handleSelectOpponentDeck = useCallback(
    async (deckId: number, _name: string) => {
      if (yourDeckId === null) return;
      const sid = await startDuel(yourDeckId, deckId);
      if (sid) {
        setSessionId(sid);
        setSelectorStep(null);
      }
    },
    [yourDeckId, startDuel],
  );

  const handleCardClick = useCallback(
    (card: CardInstance, zone: string) => {
      if (!sessionId || !isYourTurn || state?.game_over) return;
      if (zone === "hand") {
        if (card.is_land) {
          doAction(sessionId, "play_land", card.instance_id);
        } else {
          doAction(sessionId, "cast", card.instance_id);
        }
      } else if (zone === "battlefield") {
        doAction(sessionId, "tap", card.instance_id);
      } else if (zone === "command_zone") {
        doAction(sessionId, "cast", card.instance_id, "command_zone");
      }
    },
    [sessionId, doAction, isYourTurn, state?.game_over],
  );

  const handleDrop = useCallback(
    (targetZone: string, cardId: string) => {
      if (!sessionId || !isYourTurn) return;
      doAction(sessionId, "move", cardId, targetZone);
    },
    [sessionId, doAction, isYourTurn],
  );

  const handleEndTurn = useCallback(async () => {
    if (!sessionId || aiRunning) return;
    setAiRunning(true);
    const result = await endTurn(sessionId);
    if (result) {
      setAuditEntries((prev) => [
        ...prev,
        {
          turn: result.state.turn - 1,
          decisions: result.ai_decisions,
          combatResults: result.combat_results,
        },
      ]);
      setShowAudit(true);
    }
    setAiRunning(false);
  }, [sessionId, endTurn, aiRunning]);

  const handleAttackAll = useCallback(async () => {
    if (!sessionId || !player || !isYourTurn) return;
    // Select all untapped creatures as attackers
    const creatures = player.battlefield.filter(
      (c) => !c.is_land && c.type_line?.match(/creature/i) && !c.tapped,
    );
    if (creatures.length === 0) return;
    const ids = creatures.map((c) => c.instance_id);
    await declareAttackers(sessionId, ids);
  }, [sessionId, player, isYourTurn, declareAttackers]);

  const handleResolveCombat = useCallback(async () => {
    if (!sessionId) return;
    await resolveCombat(sessionId);
  }, [sessionId, resolveCombat]);

  const handleConcede = useCallback(async () => {
    if (!sessionId || state?.game_over) return;
    if (window.confirm(t("duel.concedeConfirm"))) {
      await concede(sessionId);
    }
  }, [sessionId, concede, state?.game_over, t]);

  const handleDownloadLog = useCallback(async () => {
    if (!sessionId) return;
    const data = await getFullActionLog(sessionId);
    if (!data) return;

    const lines: string[] = [
      `=== Game Action Log ===`,
      `Session: ${data.session_id}`,
      `Decks: ${data.deck_names.join(" vs ")}`,
      `Total Actions: ${data.total_actions}`,
      ``,
    ];

    let currentTurn = 0;
    for (const action of data.actions) {
      if (action.turn !== currentTurn) {
        currentTurn = action.turn;
        lines.push(`--- Turn ${currentTurn} ---`);
      }
      const cardInfo = action.card_name ? ` [${action.card_name}]` : "";
      const details = action.details ? ` — ${action.details}` : "";
      lines.push(`  P${action.player} ${action.phase} | ${action.action_type}${cardInfo}${details}`);
    }

    const blob = new Blob([lines.join("\n")], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `game-log-${sessionId.slice(0, 8)}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  }, [sessionId]);

  const handleBugReportSubmit = useCallback(
    async (description: string, stepIndex?: number, stepDescription?: string) => {
      if (!sessionId) return false;
      const res = await submitBugReport(sessionId, description, stepIndex, stepDescription);
      return !!(res.data);
    },
    [sessionId],
  );

  // ---- Deck selector flow ----
  if (selectorStep === "pick-yours") {
    return (
      <DeckSelector
        onSelect={handleSelectYourDeck}
        onImportText={() => {
          /* not supported for duel */
        }}
        onClose={() => navigate(-1)}
      />
    );
  }

  if (selectorStep === "pick-opponent") {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm">
        <div className="bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl w-full max-w-lg mx-4 overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 border-b border-gray-700">
            <h2 className="text-lg font-bold text-white">
              {t("duel.pickOpponentDeck")}
            </h2>
            <button
              onClick={() => setSelectorStep("pick-yours")}
              className="text-gray-400 hover:text-white text-xl"
            >
              &times;
            </button>
          </div>
          <div className="p-2">
            <DeckSelector
              onSelect={handleSelectOpponentDeck}
              onImportText={() => {}}
              onClose={() => setSelectorStep("pick-yours")}
            />
          </div>
        </div>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-amber-400 text-lg animate-pulse">
          {t("duel.settingUp")}
        </div>
      </div>
    );
  }

  if (!state || !player || !opponent) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-red-400">
          {error || t("duel.noGameState")}
          <button
            onClick={() => setSelectorStep("pick-yours")}
            className="ml-4 text-amber-400 underline"
          >
            {t("duel.pickDeck")}
          </button>
        </div>
      </div>
    );
  }

  // Split player battlefield
  const lands = player.battlefield.filter((c) => c.is_land);
  const creatures = player.battlefield.filter(
    (c) => !c.is_land && c.type_line?.match(/creature/i),
  );
  const others = player.battlefield.filter(
    (c) => !c.is_land && !c.type_line?.match(/creature/i),
  );
  const attackerIds = new Set(state.combat?.attackers ?? []);

  return (
    <div className="min-h-screen bg-gray-950 flex flex-col select-none touch-manipulation">
      {/* Header */}
      <div className="bg-gray-900/80 backdrop-blur border-b border-gray-700 px-2 sm:px-4 py-2 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button
            onClick={() => {
              setSelectorStep("pick-yours");
              setSessionId(null);
            }}
            className="text-gray-400 hover:text-white"
          >
            &#x2190; {t("duel.back")}
          </button>
          <h1 className="text-white font-bold">{t("duel.title")}</h1>
          <span className="text-gray-500 text-sm">
            {playerNames[0]} vs {playerNames[1]}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleDownloadLog}
            className="px-2 py-1 text-xs rounded bg-gray-800 text-gray-400 hover:text-white hover:bg-gray-700"
            title={t("duel.downloadLog", "Download game log")}
            data-testid="download-log"
          >
            &#8681; Log
          </button>
          <button
            onClick={() => setShowBugReport(true)}
            className="px-2 py-1 text-xs rounded bg-gray-800 text-red-400 hover:text-red-300 hover:bg-gray-700"
            title={t("duel.reportBug", "Report a bug")}
            data-testid="report-bug"
          >
            &#9888; Bug
          </button>
          <button
            onClick={() => setShowAudit(!showAudit)}
            className={`px-2 py-1 text-xs rounded ${
              showAudit
                ? "bg-purple-800 text-white"
                : "bg-gray-800 text-gray-400"
            }`}
            data-testid="audit-toggle"
          >
            {t("duel.audit")}
          </button>
          <button
            onClick={() => setShowLog(!showLog)}
            className={`px-2 py-1 text-xs rounded ${
              showLog
                ? "bg-gray-700 text-white"
                : "bg-gray-800 text-gray-400"
            }`}
            data-testid="log-toggle"
          >
            {t("duel.log")}
          </button>
        </div>
      </div>

      {/* Main playmat area */}
      <div className="flex-1 flex flex-col sm:flex-row overflow-hidden">
        {/* Playmat */}
        <div className="flex-1 flex flex-col p-2 sm:p-3 gap-2 overflow-y-auto pb-24 sm:pb-3">
          {/* Opponent board (top) */}
          <OpponentBoard player={opponent} playerName={playerNames[1]} />

          {/* Opponent mana pool */}
          {state.mana_enabled && opponent.mana_pool && (
            <div className="px-1">
              <ManaPoolDisplay pool={opponent.mana_pool} />
            </div>
          )}

          {/* Phase indicator (between boards) */}
          <div className="flex justify-center px-1">
            <PhaseIndicator
              phase={state.phase}
              manaPoolEmpty={
                state.mana_enabled && player.mana_pool
                  ? Object.values(player.mana_pool).every((v) => v === 0)
                  : undefined
              }
            />
          </div>

          {/* Stack (between boards) */}
          {state.stack && !state.stack.is_empty && (
            <StackDisplay
              items={state.stack.items}
              priorityPlayer={state.stack.priority_player}
              currentPlayer={0}
              onPassPriority={async () => {
                if (sessionId) {
                  const result = await passPriority(sessionId);
                  if (result.data) {
                    // passPriority returns updated state — refresh via getState
                  }
                }
              }}
            />
          )}

          {/* Combat zone (middle) */}
          <CombatZone
            combat={state.combat}
            playerBattlefield={player.battlefield}
            opponentBattlefield={opponent.battlefield}
          />

          {/* Your board */}
          <div className="flex items-center gap-2 px-1 flex-wrap">
            <span className="text-sm font-bold text-green-400">
              {playerNames[0]}
            </span>
            <span className="text-xs text-gray-400">({t("duel.you")})</span>
            {state.mana_enabled && player.mana_pool && (
              <ManaPoolDisplay pool={player.mana_pool} />
            )}
            <span className="text-xs text-green-300 ml-auto" data-testid="player-life">
              {t("duel.life")}: {player.life}
            </span>
            <span className="text-xs text-blue-300" data-testid="player-library">
              {t("duel.library")}: {player.library_count}
            </span>
          </div>

          {/* Command zone */}
          {player.command_zone.length > 0 && (
            <PlaymatZone
              zoneName="command_zone"
              label={t("duel.commandZone")}
              onDrop={(cardId) => handleDrop("command_zone", cardId)}
              count={player.command_zone.length}
              compact
            >
              <AnimatePresence>
                {player.command_zone.map((card) => (
                  <AnimatedCard
                    key={card.instance_id}
                    layoutId={`card-${card.instance_id}`}
                  >
                    <CardToken
                      card={card}
                      size="md"
                      onClick={(c) => handleCardClick(c, "command_zone")}
                    />
                  </AnimatedCard>
                ))}
              </AnimatePresence>
            </PlaymatZone>
          )}

          {/* Battlefield */}
          <PlaymatZone
            zoneName="battlefield"
            label={t("duel.battlefield")}
            onDrop={(cardId) => handleDrop("battlefield", cardId)}
            count={player.battlefield.length}
            className="flex-1 min-h-[160px]"
          >
            <div className="w-full space-y-2">
              {creatures.length > 0 && (
                <div>
                  <span className="text-[9px] text-gray-500 uppercase">
                    {t("duel.creatures")}
                  </span>
                  <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-6 gap-1 mt-0.5">
                    <AnimatePresence>
                      {creatures.map((card) => (
                        <AnimatedCard
                          key={card.instance_id}
                          layoutId={`card-${card.instance_id}`}
                          tapped={card.tapped}
                          attacking={attackerIds.has(card.instance_id)}
                        >
                          <CardToken
                            card={card}
                            size="md"
                            onClick={(c) => handleCardClick(c, "battlefield")}
                          />
                        </AnimatedCard>
                      ))}
                    </AnimatePresence>
                  </div>
                </div>
              )}
              {others.length > 0 && (
                <div>
                  <span className="text-[9px] text-gray-500 uppercase">
                    {t("duel.other")}
                  </span>
                  <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-6 gap-1 mt-0.5">
                    <AnimatePresence>
                      {others.map((card) => (
                        <AnimatedCard
                          key={card.instance_id}
                          layoutId={`card-${card.instance_id}`}
                          tapped={card.tapped}
                        >
                          <CardToken
                            card={card}
                            size="md"
                            onClick={(c) => handleCardClick(c, "battlefield")}
                          />
                        </AnimatedCard>
                      ))}
                    </AnimatePresence>
                  </div>
                </div>
              )}
              {lands.length > 0 && (
                <div>
                  <span className="text-[9px] text-gray-500 uppercase">
                    {t("duel.lands")}
                  </span>
                  <div className="grid grid-cols-4 sm:grid-cols-6 md:grid-cols-8 gap-0.5 mt-0.5">
                    <AnimatePresence>
                      {lands.map((card) => (
                        <AnimatedCard
                          key={card.instance_id}
                          layoutId={`card-${card.instance_id}`}
                          tapped={card.tapped}
                        >
                          <CardToken
                            card={card}
                            size="sm"
                            onClick={(c) => handleCardClick(c, "battlefield")}
                          />
                        </AnimatedCard>
                      ))}
                    </AnimatePresence>
                  </div>
                </div>
              )}
            </div>
          </PlaymatZone>

          {/* Hand */}
          <PlaymatZone
            zoneName="hand"
            label={t("duel.hand")}
            onDrop={(cardId) => handleDrop("hand", cardId)}
            count={player.hand?.length ?? 0}
            className="bg-gray-900/60"
          >
            <div className="flex gap-1 overflow-x-auto pb-1 justify-start sm:justify-center touch-pan-x" data-testid="hand-zone">
              <AnimatePresence>
                {(player.hand ?? []).map((card) => (
                  <AnimatedCard
                    key={card.instance_id}
                    layoutId={`card-${card.instance_id}`}
                  >
                    <CardToken
                      card={card}
                      size="lg"
                      onClick={(c) => handleCardClick(c, "hand")}
                    />
                  </AnimatedCard>
                ))}
              </AnimatePresence>
            </div>
          </PlaymatZone>
        </div>

        {/* AI Audit sidebar */}
        {showAudit && (
          <div className="hidden sm:block w-72 border-l border-purple-800/50 p-2 flex-shrink-0 overflow-y-auto bg-gray-900/50">
            <DuelAuditPanel
              entries={auditEntries}
              onClear={() => setAuditEntries([])}
            />
          </div>
        )}

        {/* Action Log sidebar */}
        {showLog && (
          <div className="hidden sm:block w-64 border-l border-gray-700 p-2 flex-shrink-0">
            <ActionLog
              actions={state.action_log}
              currentTurn={state.turn}
            />
          </div>
        )}
      </div>

      {/* Controls bar */}
      <DuelControls
        isYourTurn={isYourTurn}
        phase={state.phase}
        turn={state.turn}
        gameOver={state.game_over}
        winner={state.winner}
        playerLife={player.life}
        opponentLife={opponent.life}
        onEndTurn={handleEndTurn}
        onAttackAll={handleAttackAll}
        onConcede={handleConcede}
        onResolveCombat={handleResolveCombat}
        hasCombat={state.combat !== null && !state.combat.damage_dealt}
        aiRunning={aiRunning}
      />

      {/* Bug Report Modal */}
      {showBugReport && (
        <BugReportModal
          actions={state.action_log}
          onSubmit={handleBugReportSubmit}
          onClose={() => setShowBugReport(false)}
        />
      )}
    </div>
  );
}
