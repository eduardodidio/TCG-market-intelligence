import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { motion } from "framer-motion";
import { useArena } from "../api/arena";
import type { AIvsAIResult, TournamentResult } from "../api/arena";
import type { StreamEvent } from "../api/duel";
import DeckSelector from "../components/goldfish/DeckSelector";
import PlayByPlayLog from "../components/goldfish/PlayByPlayLog";
import TournamentResults from "../components/goldfish/TournamentResults";

const prefersReducedMotion =
  typeof window !== "undefined"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : false;

type Tab = "duel" | "tournament";

export default function ArenaPage() {
  const { t } = useTranslation();
  const { loading, error, runAIvsAI, runTournament } = useArena();

  const [tab, setTab] = useState<Tab>("duel");

  // Quick Duel state
  const [showDuelSelector, setShowDuelSelector] = useState(false);
  const [duelMode, setDuelMode] = useState<"instant" | "stream">("instant");
  const [duelResult, setDuelResult] = useState<AIvsAIResult | null>(null);
  const [showPlayByPlay, setShowPlayByPlay] = useState(false);

  // Tournament state
  const [showTournamentSelector, setShowTournamentSelector] = useState(false);
  const [gamesPerMatchup, setGamesPerMatchup] = useState(5);
  const [tournamentResult, setTournamentResult] =
    useState<TournamentResult | null>(null);

  // Streaming duel state (F221)
  const [streamLog, setStreamLog] = useState<StreamEvent[]>([]);
  const [streaming, setStreaming] = useState(false);

  // ---------------------------------------------------------------------------
  // Quick Duel handlers
  // ---------------------------------------------------------------------------

  const handleDuelDecksSelected = async (deckIds: number[]) => {
    setShowDuelSelector(false);
    if (deckIds.length < 2) return;
    const result = await runAIvsAI(deckIds[0], deckIds[1]);
    if (result) {
      setDuelResult(result);
      setShowPlayByPlay(false);
    }
  };

  // ---------------------------------------------------------------------------
  // Streaming duel handler (F221)
  // ---------------------------------------------------------------------------

  const handleStreamDuel = useCallback(async (deckIds: number[]) => {
    setShowDuelSelector(false);
    if (deckIds.length < 2) return;
    setStreaming(true);
    setStreamLog([]);
    setDuelResult(null);

    const token = localStorage.getItem("auth_token");
    const resp = await fetch("/api/v1/duel/ai-vs-ai/stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        deck_id_a: deckIds[0],
        deck_id_b: deckIds[1],
        max_turns: 30,
        difficulty: "basic",
      }),
    });

    const reader = resp.body?.getReader();
    const decoder = new TextDecoder();
    if (!reader) {
      setStreaming(false);
      return;
    }

    let buffer = "";
    // eslint-disable-next-line no-constant-condition
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines.pop() || "";
      for (const line of lines) {
        const match = line.match(/^data: (.+)$/);
        if (match) {
          try {
            const event = JSON.parse(match[1]) as StreamEvent;
            setStreamLog((prev) => [...prev, event]);
          } catch {
            /* ignore parse errors */
          }
        }
      }
    }
    setStreaming(false);
  }, []);

  // ---------------------------------------------------------------------------
  // Tournament handlers
  // ---------------------------------------------------------------------------

  const handleTournamentDecksSelected = async (deckIds: number[]) => {
    setShowTournamentSelector(false);
    if (deckIds.length < 2) return;
    const result = await runTournament(deckIds, gamesPerMatchup);
    if (result) {
      setTournamentResult(result);
    }
  };

  // ---------------------------------------------------------------------------
  // Render helpers
  // ---------------------------------------------------------------------------

  const renderTabButton = (tabKey: Tab, label: string) => (
    <button
      key={tabKey}
      onClick={() => setTab(tabKey)}
      className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
        tab === tabKey
          ? "text-amber-400 border-amber-400"
          : "text-gray-400 border-transparent hover:text-gray-200"
      }`}
      data-testid={`tab-${tabKey}`}
    >
      {label}
    </button>
  );

  const renderDuelTab = () => (
    <div className="space-y-6" data-testid="duel-tab">
      {/* Start button */}
      <div className="flex items-center gap-4">
        <button
          onClick={() => { setDuelMode("instant"); setShowDuelSelector(true); }}
          disabled={loading || streaming}
          className="px-6 py-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-30 text-white rounded-lg font-medium transition-colors"
          data-testid="start-duel-btn"
        >
          {t("arena.startDuel")}
        </button>
        <button
          onClick={() => { setDuelMode("stream"); setShowDuelSelector(true); }}
          disabled={loading || streaming}
          className="px-6 py-2 bg-purple-600 hover:bg-purple-500 disabled:opacity-30 text-white rounded-lg font-medium transition-colors"
          data-testid="stream-duel-btn"
        >
          {streaming ? t("arena.streaming", "Streaming...") : t("arena.streamDuel", "Stream Duel")}
        </button>
        {duelResult && (
          <button
            onClick={() => {
              setDuelResult(null);
              setShowDuelSelector(true);
            }}
            className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-lg text-sm transition-colors"
          >
            {t("arena.newDuel")}
          </button>
        )}
      </div>

      {/* Loading */}
      {loading && (
        <div
          className="flex items-center gap-3 text-amber-400 animate-pulse"
          data-testid="duel-loading"
        >
          <svg
            className="animate-spin h-5 w-5"
            viewBox="0 0 24 24"
            fill="none"
          >
            <circle
              className="opacity-25"
              cx="12"
              cy="12"
              r="10"
              stroke="currentColor"
              strokeWidth="4"
            />
            <path
              className="opacity-75"
              fill="currentColor"
              d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
            />
          </svg>
          {t("arena.aiPlaying")}
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="text-red-400 text-sm" data-testid="arena-error">
          {error}
        </div>
      )}

      {/* Result card */}
      {duelResult && !loading && (
        <div
          className="bg-gray-800 rounded-xl border border-gray-700 p-5 space-y-4"
          data-testid="duel-result"
        >
          {/* Winner announcement */}
          <div className="text-center">
            <div className="text-xs text-gray-400 uppercase tracking-wider mb-1">
              {t("arena.winner")}
            </div>
            <motion.div
              className="text-2xl font-bold text-amber-400"
              data-testid="duel-winner"
              initial={prefersReducedMotion ? false : { scale: 0.5, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={
                prefersReducedMotion
                  ? { duration: 0 }
                  : { type: "spring", stiffness: 260, damping: 20 }
              }
            >
              {duelResult.winner_deck}
            </motion.div>
          </div>

          {/* Stats row */}
          <div className="flex justify-center gap-6 text-sm">
            <div className="text-center">
              <div className="text-gray-400">{t("arena.turns")}</div>
              <div className="text-white font-semibold">
                {duelResult.turns}
              </div>
            </div>
            <div className="text-center">
              <div className="text-gray-400">{t("arena.killMethod")}</div>
              <div className="text-white font-semibold">
                {duelResult.kill_method}
              </div>
            </div>
            <div className="text-center">
              <div className="text-gray-400">{t("arena.finalLife")}</div>
              <div className="text-white font-semibold">
                {duelResult.final_life[0]} vs {duelResult.final_life[1]}
              </div>
            </div>
          </div>

          {/* Play-by-play toggle */}
          {duelResult.play_by_play.length > 0 && (
            <div>
              <button
                onClick={() => setShowPlayByPlay(!showPlayByPlay)}
                className="text-sm text-gray-400 hover:text-amber-400 transition-colors"
                data-testid="toggle-play-by-play"
              >
                {showPlayByPlay
                  ? t("arena.hidePlayByPlay")
                  : t("arena.showPlayByPlay")}{" "}
                ({duelResult.play_by_play.length})
              </button>
              {showPlayByPlay && (
                <motion.div
                  className="mt-3 w-full lg:w-2/3"
                  initial={prefersReducedMotion ? false : "hidden"}
                  animate="visible"
                  variants={
                    prefersReducedMotion
                      ? undefined
                      : {
                          hidden: {},
                          visible: {
                            transition: { staggerChildren: 0.05 },
                          },
                        }
                  }
                  data-testid="play-by-play-animated"
                >
                  <PlayByPlayLog entries={duelResult.play_by_play} />
                </motion.div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Stream log (F221) */}
      {streamLog.length > 0 && (
        <div
          className="mt-4 bg-gray-900 border border-gray-700 rounded-lg p-4 max-h-96 overflow-y-auto"
          data-testid="stream-log"
        >
          <h3 className="text-sm font-bold text-amber-400 mb-2">
            {t("arena.playByPlayStream", "Play-by-Play")}
          </h3>
          {streamLog.map((evt, i) => (
            <div key={i} className="text-xs text-gray-300 mb-1">
              {evt.type === "start" && (
                <span className="text-white font-bold">
                  {evt.deck_names?.join(" vs ")} — Game Start!
                </span>
              )}
              {evt.type === "action" && (
                <span>
                  <span className="text-amber-400">T{evt.turn}</span>{" "}
                  <span className="text-cyan-400">{evt.player}</span>{" "}
                  {evt.action === "play_land" ? "[Land]" : "[Cast]"}{" "}
                  <span className="text-white">{evt.card}</span>
                </span>
              )}
              {evt.type === "combat" && (
                <span className="text-red-400">
                  [Combat] T{evt.turn} {evt.player} attacks with{" "}
                  {evt.attackers?.join(", ")}
                </span>
              )}
              {evt.type === "life_update" && (
                <span className="text-green-400">
                  [Life]{" "}
                  {evt.life &&
                    Object.entries(evt.life)
                      .map(([n, l]) => `${n}: ${l}`)
                      .join(" | ")}
                </span>
              )}
              {evt.type === "end" && (
                <span className="text-yellow-400 font-bold">
                  [Winner] {evt.winner} wins in {evt.turns} turns! Final life:{" "}
                  {evt.final_life?.join(" / ")}
                </span>
              )}
            </div>
          ))}
          {streaming && (
            <div className="text-gray-500 text-xs animate-pulse mt-2">
              {t("arena.gameInProgress", "Game in progress...")}
            </div>
          )}
        </div>
      )}

      {/* Deck selector modal */}
      {showDuelSelector && (
        <div className="max-h-[80vh] overflow-y-auto sm:max-h-none sm:overflow-visible" data-testid="deck-selector-wrapper">
          <DeckSelector
            mode="dual"
            onSelect={() => {}}
            onSelectMultiple={duelMode === "stream" ? handleStreamDuel : handleDuelDecksSelected}
            onImportText={() => {}}
            onClose={() => setShowDuelSelector(false)}
          />
        </div>
      )}
    </div>
  );

  const renderTournamentTab = () => (
    <div className="space-y-6" data-testid="tournament-tab">
      {/* Config + start */}
      <div className="flex items-center gap-4 flex-wrap">
        <button
          onClick={() => setShowTournamentSelector(true)}
          disabled={loading}
          className="px-6 py-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-30 text-white rounded-lg font-medium transition-colors"
          data-testid="start-tournament-btn"
        >
          {t("arena.startTournament")}
        </button>

        <label className="flex items-center gap-2 text-sm text-gray-300">
          {t("arena.gamesPerMatchup")}
          <input
            type="number"
            min={1}
            max={10}
            value={gamesPerMatchup}
            onChange={(e) =>
              setGamesPerMatchup(
                Math.max(1, Math.min(10, Number(e.target.value) || 1)),
              )
            }
            className="w-16 px-2 py-1 bg-gray-800 border border-gray-600 rounded text-white text-sm text-center"
            data-testid="games-per-matchup"
          />
        </label>

        {tournamentResult && (
          <button
            onClick={() => {
              setTournamentResult(null);
              setShowTournamentSelector(true);
            }}
            className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-lg text-sm transition-colors"
          >
            {t("arena.newTournament")}
          </button>
        )}
      </div>

      {/* Loading */}
      {loading && (
        <div
          className="flex items-center gap-3 text-amber-400 animate-pulse"
          data-testid="tournament-loading"
        >
          <svg
            className="animate-spin h-5 w-5"
            viewBox="0 0 24 24"
            fill="none"
          >
            <circle
              className="opacity-25"
              cx="12"
              cy="12"
              r="10"
              stroke="currentColor"
              strokeWidth="4"
            />
            <path
              className="opacity-75"
              fill="currentColor"
              d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
            />
          </svg>
          {t("arena.tournamentRunning")}
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="text-red-400 text-sm" data-testid="arena-error">
          {error}
        </div>
      )}

      {/* Tournament results */}
      {tournamentResult && !loading && (
        <TournamentResults result={tournamentResult} />
      )}

      {/* Deck selector modal */}
      {showTournamentSelector && (
        <div className="max-h-[80vh] overflow-y-auto sm:max-h-none sm:overflow-visible" data-testid="tournament-deck-selector-wrapper">
          <DeckSelector
            mode="arena"
            onSelect={() => {}}
            onSelectMultiple={handleTournamentDecksSelected}
            onImportText={() => {}}
            onClose={() => setShowTournamentSelector(false)}
          />
        </div>
      )}
    </div>
  );

  return (
    <div className="max-w-5xl mx-auto px-2 sm:px-0">
      <h1 className="text-2xl font-bold text-gray-900 dark:text-white mb-1">
        {t("arena.title")}
      </h1>
      <p className="text-gray-500 dark:text-gray-400 text-sm mb-6">
        {t("arena.subtitle")}
      </p>

      {/* Tabs */}
      <div className="flex border-b border-gray-700 mb-6">
        {renderTabButton("duel", t("arena.quickDuel"))}
        {renderTabButton("tournament", t("arena.tournament"))}
      </div>

      {/* Tab content */}
      {tab === "duel" && renderDuelTab()}
      {tab === "tournament" && renderTournamentTab()}
    </div>
  );
}
