import { useState } from "react";
import { useTranslation } from "react-i18next";
import { motion } from "framer-motion";
import { useMultiplayer } from "../api/multiplayer";
import type { MultiplayerResult } from "../api/multiplayer";
import DeckSelector from "../components/goldfish/DeckSelector";
import PlayByPlayLog from "../components/goldfish/PlayByPlayLog";

const prefersReducedMotion =
  typeof window !== "undefined"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : false;

const DIFFICULTIES = ["basic", "intermediate", "expert"] as const;

const PLAYER_TEXT_COLORS = [
  "text-blue-400",
  "text-red-400",
  "text-emerald-400",
  "text-amber-400",
];

const PLAYER_BG_COLORS = [
  "bg-blue-900/30 border-blue-700/50",
  "bg-red-900/30 border-red-700/50",
  "bg-emerald-900/30 border-emerald-700/50",
  "bg-amber-900/30 border-amber-700/50",
];

export default function MultiplayerPage() {
  const { t } = useTranslation();
  const { loading, error, result, run, reset } = useMultiplayer();

  const [showSelector, setShowSelector] = useState(false);
  const [difficulty, setDifficulty] = useState<string>("basic");
  const [showPlayByPlay, setShowPlayByPlay] = useState(false);

  // -------------------------------------------------------------------------
  // Handlers
  // -------------------------------------------------------------------------

  const handleDecksSelected = async (deckIds: number[]) => {
    setShowSelector(false);
    if (deckIds.length < 3) return;
    setShowPlayByPlay(false);
    await run({
      deck_ids: deckIds,
      difficulty,
      max_turns: 50,
    });
  };

  const handleNewGame = () => {
    reset();
    setShowSelector(true);
    setShowPlayByPlay(false);
  };

  // -------------------------------------------------------------------------
  // Render helpers
  // -------------------------------------------------------------------------

  const renderSetup = () => (
    <div className="space-y-6" data-testid="multiplayer-setup">
      {/* Difficulty selector */}
      <div className="flex items-center gap-4 flex-wrap">
        <label className="text-sm text-gray-600 dark:text-gray-300 font-medium">
          {t("multiplayer.difficulty", "Difficulty")}:
        </label>
        <div className="flex gap-2">
          {DIFFICULTIES.map((d) => (
            <button
              key={d}
              onClick={() => setDifficulty(d)}
              className={`px-3 py-1.5 text-sm rounded-lg font-medium transition-colors ${
                difficulty === d
                  ? "bg-purple-600 text-white"
                  : "bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-300 dark:hover:bg-gray-600"
              }`}
              data-testid={`difficulty-${d}`}
            >
              {t(`multiplayer.difficulty_${d}`, d.charAt(0).toUpperCase() + d.slice(1))}
            </button>
          ))}
        </div>
      </div>

      {/* Action buttons */}
      <div className="flex items-center gap-4">
        <button
          onClick={() => setShowSelector(true)}
          disabled={loading}
          className="px-6 py-2 bg-purple-600 hover:bg-purple-500 disabled:opacity-30 text-white rounded-lg font-medium transition-colors"
          data-testid="select-decks-btn"
        >
          {t("multiplayer.selectDecks", "Select Decks (3-4)")}
        </button>
        {result && (
          <button
            onClick={handleNewGame}
            className="px-4 py-2 bg-gray-200 dark:bg-gray-700 hover:bg-gray-300 dark:hover:bg-gray-600 text-gray-800 dark:text-white rounded-lg text-sm transition-colors"
          >
            {t("multiplayer.newGame", "New Game")}
          </button>
        )}
      </div>
    </div>
  );

  const renderLoading = () => (
    <div
      className="flex items-center gap-3 text-purple-500 dark:text-purple-400 animate-pulse"
      data-testid="multiplayer-loading"
    >
      <svg className="animate-spin h-5 w-5" viewBox="0 0 24 24" fill="none">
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
      {t("multiplayer.running", "Multiplayer game in progress...")}
    </div>
  );

  const renderResults = (data: MultiplayerResult) => {
    const deckNames = data.play_by_play.length > 0
      ? [...new Set(data.play_by_play.map((e) => e.player_name))]
      : [];

    return (
      <div
        className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-5 space-y-6"
        data-testid="multiplayer-result"
      >
        {/* Winner banner */}
        <div className="text-center">
          <div className="text-xs text-gray-400 uppercase tracking-wider mb-1">
            {t("multiplayer.winner", "Winner")}
          </div>
          <motion.div
            className="text-2xl font-bold bg-gradient-to-r from-purple-400 to-amber-400 bg-clip-text text-transparent"
            data-testid="multiplayer-winner"
            initial={prefersReducedMotion ? false : { scale: 0.5, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={
              prefersReducedMotion
                ? { duration: 0 }
                : { type: "spring", stiffness: 260, damping: 20 }
            }
          >
            {data.winner_deck}
          </motion.div>
        </div>

        {/* Summary stats */}
        <div className="flex justify-center gap-6 text-sm">
          <div className="text-center">
            <div className="text-gray-400">{t("multiplayer.players", "Players")}</div>
            <div className="text-gray-900 dark:text-white font-semibold">
              {data.num_players}
            </div>
          </div>
          <div className="text-center">
            <div className="text-gray-400">{t("multiplayer.totalTurns", "Total Turns")}</div>
            <div className="text-gray-900 dark:text-white font-semibold">
              {data.total_turns}
            </div>
          </div>
        </div>

        {/* Player cards */}
        <div>
          <h3 className="text-sm font-semibold text-gray-600 dark:text-gray-300 mb-3">
            {t("multiplayer.playerSummary", "Player Summary")}
          </h3>
          <div
            className="grid grid-cols-2 md:grid-cols-4 gap-3"
            data-testid="player-summary-grid"
          >
            {Array.from({ length: data.num_players }).map((_, i) => {
              const isWinner = i === data.winner;
              const eliminated = data.elimination_order.indexOf(i);
              const deckName = deckNames[i] ?? `Player ${i + 1}`;
              const bgColor = PLAYER_BG_COLORS[i] ?? PLAYER_BG_COLORS[0];
              const textColor = PLAYER_TEXT_COLORS[i] ?? PLAYER_TEXT_COLORS[0];

              return (
                <div
                  key={i}
                  className={`rounded-lg border p-3 ${bgColor} ${
                    isWinner ? "ring-2 ring-amber-400" : ""
                  }`}
                  data-testid={`player-card-${i}`}
                >
                  <div className={`font-semibold text-sm truncate ${textColor}`}>
                    {deckName}
                  </div>
                  <div className="mt-2 space-y-1 text-xs text-gray-400">
                    <div>
                      {t("multiplayer.life", "Life")}:{" "}
                      <span className="text-gray-900 dark:text-white font-medium">
                        {data.final_life[i] ?? "?"}
                      </span>
                    </div>
                    <div>
                      {isWinner ? (
                        <span className="text-amber-400 font-semibold">
                          {t("multiplayer.winnerLabel", "WINNER")}
                        </span>
                      ) : eliminated >= 0 ? (
                        <span className="text-gray-500">
                          {t("multiplayer.eliminatedAt", "Eliminated")} #{eliminated + 1}
                        </span>
                      ) : (
                        <span className="text-gray-500">-</span>
                      )}
                    </div>
                    {data.kill_methods[i] && (
                      <div className="text-gray-500">
                        {data.kill_methods[i]}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Elimination timeline */}
        {data.elimination_order.length > 0 && (
          <div>
            <h3 className="text-sm font-semibold text-gray-600 dark:text-gray-300 mb-2">
              {t("multiplayer.eliminationOrder", "Elimination Order")}
            </h3>
            <ol className="list-decimal list-inside space-y-1 text-sm text-gray-600 dark:text-gray-300">
              {data.elimination_order.map((playerIdx, pos) => {
                const name = deckNames[playerIdx] ?? `Player ${playerIdx + 1}`;
                const textColor = PLAYER_TEXT_COLORS[playerIdx] ?? PLAYER_TEXT_COLORS[0];
                return (
                  <li key={pos} data-testid={`elimination-${pos}`}>
                    <span className={`font-medium ${textColor}`}>{name}</span>
                    {data.kill_methods[playerIdx] && (
                      <span className="text-gray-400 ml-2">
                        ({data.kill_methods[playerIdx]})
                      </span>
                    )}
                  </li>
                );
              })}
            </ol>
          </div>
        )}

        {/* Play-by-play toggle */}
        {data.play_by_play.length > 0 && (
          <div>
            <button
              onClick={() => setShowPlayByPlay(!showPlayByPlay)}
              className="text-sm text-gray-500 dark:text-gray-400 hover:text-purple-500 dark:hover:text-purple-400 transition-colors"
              data-testid="toggle-play-by-play"
            >
              {showPlayByPlay
                ? t("arena.hidePlayByPlay", "Hide Play-by-Play")
                : t("arena.showPlayByPlay", "Show Play-by-Play")}{" "}
              ({data.play_by_play.length})
            </button>
            {showPlayByPlay && (
              <motion.div
                className="mt-3"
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
                <PlayByPlayLog entries={data.play_by_play} />
              </motion.div>
            )}
          </div>
        )}
      </div>
    );
  };

  // -------------------------------------------------------------------------
  // Main render
  // -------------------------------------------------------------------------

  return (
    <div className="max-w-5xl mx-auto px-2 sm:px-0">
      <h1 className="text-2xl font-bold text-gray-900 dark:text-white mb-1">
        {t("multiplayer.title", "Multiplayer")}
      </h1>
      <p className="text-gray-500 dark:text-gray-400 text-sm mb-6">
        {t(
          "multiplayer.subtitle",
          "Free-for-all battles with 3-4 AI-controlled decks",
        )}
      </p>

      {renderSetup()}

      {loading && <div className="mt-6">{renderLoading()}</div>}

      {error && (
        <div className="mt-4 text-red-500 dark:text-red-400 text-sm" data-testid="multiplayer-error">
          {error}
        </div>
      )}

      {result && !loading && <div className="mt-6">{renderResults(result)}</div>}

      {/* Deck selector modal */}
      {showSelector && (
        <div
          className="max-h-[80vh] overflow-y-auto sm:max-h-none sm:overflow-visible"
          data-testid="deck-selector-wrapper"
        >
          <DeckSelector
            mode="arena"
            onSelect={() => {}}
            onSelectMultiple={handleDecksSelected}
            onImportText={() => {}}
            onClose={() => setShowSelector(false)}
          />
        </div>
      )}
    </div>
  );
}
