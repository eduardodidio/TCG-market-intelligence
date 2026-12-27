import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useArena } from "../api/arena";
import type { AIvsAIResult, TournamentResult } from "../api/arena";
import DeckSelector from "../components/goldfish/DeckSelector";
import PlayByPlayLog from "../components/goldfish/PlayByPlayLog";
import TournamentResults from "../components/goldfish/TournamentResults";

type Tab = "duel" | "tournament";

export default function ArenaPage() {
  const { t } = useTranslation();
  const { loading, error, runAIvsAI, runTournament } = useArena();

  const [tab, setTab] = useState<Tab>("duel");

  // Quick Duel state
  const [showDuelSelector, setShowDuelSelector] = useState(false);
  const [duelResult, setDuelResult] = useState<AIvsAIResult | null>(null);
  const [showPlayByPlay, setShowPlayByPlay] = useState(false);

  // Tournament state
  const [showTournamentSelector, setShowTournamentSelector] = useState(false);
  const [gamesPerMatchup, setGamesPerMatchup] = useState(5);
  const [tournamentResult, setTournamentResult] =
    useState<TournamentResult | null>(null);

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
          onClick={() => setShowDuelSelector(true)}
          disabled={loading}
          className="px-6 py-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-30 text-white rounded-lg font-medium transition-colors"
          data-testid="start-duel-btn"
        >
          {t("arena.startDuel")}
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
            <div
              className="text-2xl font-bold text-amber-400"
              data-testid="duel-winner"
            >
              {duelResult.winner_deck}
            </div>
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
                <div className="mt-3">
                  <PlayByPlayLog entries={duelResult.play_by_play} />
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Deck selector modal */}
      {showDuelSelector && (
        <DeckSelector
          mode="dual"
          onSelect={() => {}}
          onSelectMultiple={handleDuelDecksSelected}
          onImportText={() => {}}
          onClose={() => setShowDuelSelector(false)}
        />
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
        <DeckSelector
          mode="arena"
          onSelect={() => {}}
          onSelectMultiple={handleTournamentDecksSelected}
          onImportText={() => {}}
          onClose={() => setShowTournamentSelector(false)}
        />
      )}
    </div>
  );

  return (
    <div className="max-w-5xl mx-auto">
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
