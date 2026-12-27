import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { useLeaderboard, useGameHistory } from "../api/duel";
import type { LeaderboardEntry, GameResult } from "../api/duel";
import { Breadcrumb } from "../components/Breadcrumb";
import { EmptyState } from "../components/EmptyState";
import { ErrorBanner } from "../components/ErrorBanner";
import { LoadingSpinner } from "../components/LoadingSpinner";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function winRateColor(rate: number): string {
  if (rate > 60) return "text-emerald-400";
  if (rate >= 40) return "text-yellow-400";
  return "text-red-400";
}

function winRateBgColor(rate: number): string {
  if (rate > 60) return "bg-emerald-500";
  if (rate >= 40) return "bg-yellow-500";
  return "bg-red-500";
}

function gameTypeBadge(type: string): { label: string; className: string } {
  const lower = type.toLowerCase();
  if (lower.includes("tournament")) {
    return { label: "Tournament", className: "bg-amber-500/20 text-amber-400" };
  }
  if (lower.includes("ai") || lower.includes("arena")) {
    return { label: "AI vs AI", className: "bg-purple-500/20 text-purple-400" };
  }
  return { label: "Duel", className: "bg-blue-500/20 text-blue-400" };
}

function relativeTime(isoDate: string): string {
  try {
    const diff = Date.now() - new Date(isoDate).getTime();
    const seconds = Math.floor(diff / 1000);
    if (seconds < 60) return `${seconds}s ago`;
    const minutes = Math.floor(seconds / 60);
    if (minutes < 60) return `${minutes}m ago`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return `${hours}h ago`;
    const days = Math.floor(hours / 24);
    return `${days}d ago`;
  } catch {
    return isoDate;
  }
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function LeaderboardTable({
  entries,
  t,
}: {
  entries: LeaderboardEntry[];
  t: (key: string) => string;
}) {
  if (entries.length === 0) {
    return (
      <EmptyState
        title={t("leaderboard.emptyTitle")}
        description={t("leaderboard.emptyDescription")}
      />
    );
  }

  return (
    <div className="overflow-x-auto" data-testid="leaderboard-table">
      <table className="w-full text-sm text-left">
        <thead>
          <tr className="border-b border-slate-700 text-slate-400">
            <th className="px-3 py-2">{t("leaderboard.rank")}</th>
            <th className="px-3 py-2">{t("leaderboard.deckName")}</th>
            <th className="px-3 py-2 text-center">{t("leaderboard.wins")}</th>
            <th className="px-3 py-2 text-center">{t("leaderboard.losses")}</th>
            <th className="px-3 py-2 text-center">{t("leaderboard.winRate")}</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => {
            return (
              <tr
                key={`${entry.rank}-${entry.deck_name}`}
                className="border-b border-slate-800 hover:bg-slate-800/50"
                data-testid={`leaderboard-row-${entry.rank}`}
              >
                <td className="px-3 py-2 text-slate-300 font-mono">
                  #{entry.rank}
                </td>
                <td className="px-3 py-2">
                  {entry.deck_id ? (
                    <Link
                      to={`/decks/${entry.deck_id}`}
                      className="text-blue-400 hover:underline"
                      data-testid={`deck-link-${entry.deck_id}`}
                    >
                      {entry.deck_name}
                    </Link>
                  ) : (
                    <span className="text-white">{entry.deck_name}</span>
                  )}
                </td>
                <td className="px-3 py-2 text-center text-emerald-400">
                  {entry.wins}
                </td>
                <td className="px-3 py-2 text-center text-red-400">
                  {entry.losses}
                </td>
                <td className="px-3 py-2 text-center">
                  <div className="flex items-center justify-center gap-2">
                    <div className="w-16 h-2 bg-slate-700 rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full ${winRateBgColor(entry.win_rate)}`}
                        style={{ width: `${Math.min(entry.win_rate, 100)}%` }}
                        data-testid={`winrate-bar-${entry.rank}`}
                      />
                    </div>
                    <span
                      className={`font-mono text-xs ${winRateColor(entry.win_rate)}`}
                      data-testid={`winrate-value-${entry.rank}`}
                    >
                      {entry.win_rate.toFixed(1)}%
                    </span>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function RecentGamesList({
  games,
  t,
}: {
  games: GameResult[];
  t: (key: string) => string;
}) {
  if (games.length === 0) {
    return (
      <EmptyState
        title={t("leaderboard.noGames")}
        description={t("leaderboard.noGamesDescription")}
      />
    );
  }

  return (
    <div className="space-y-2" data-testid="recent-games-list">
      {games.map((game) => {
        const badge = gameTypeBadge(game.game_type);
        const winnerName =
          game.winner_idx === 0
            ? game.deck_a_name
            : game.winner_idx === 1
              ? game.deck_b_name ?? "Unknown"
              : null;

        return (
          <div
            key={game.id}
            className="flex items-center gap-3 rounded-lg bg-slate-800/60 border border-slate-700 px-4 py-3"
            data-testid={`game-row-${game.id}`}
          >
            {/* Game type badge */}
            <span
              className={`text-xs font-medium px-2 py-0.5 rounded-full whitespace-nowrap ${badge.className}`}
              data-testid={`game-type-badge-${game.id}`}
            >
              {badge.label}
            </span>

            {/* Match info */}
            <div className="flex-1 min-w-0">
              <div className="text-sm text-slate-200 truncate">
                <span
                  className={
                    game.winner_idx === 0 ? "font-bold text-white" : ""
                  }
                >
                  {game.deck_a_name}
                </span>
                {game.deck_b_name && (
                  <>
                    <span className="text-slate-500 mx-1">vs</span>
                    <span
                      className={
                        game.winner_idx === 1 ? "font-bold text-white" : ""
                      }
                    >
                      {game.deck_b_name}
                    </span>
                  </>
                )}
              </div>
              {winnerName && (
                <div className="text-xs text-emerald-400 mt-0.5">
                  {winnerName} {t("leaderboard.won")}
                  {game.kill_method && (
                    <span className="text-slate-500 ml-1">
                      ({game.kill_method})
                    </span>
                  )}
                </div>
              )}
            </div>

            {/* Turns + time */}
            <div className="text-right flex-shrink-0">
              <div className="text-xs text-slate-400">
                {game.total_turns} {t("leaderboard.turns")}
              </div>
              <div
                className="text-xs text-slate-500"
                data-testid={`game-time-${game.id}`}
              >
                {relativeTime(game.played_at)}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

export default function LeaderboardPage() {
  const { t } = useTranslation();
  const {
    data: leaderboard,
    loading: lbLoading,
    error: lbError,
    refetch: lbRefetch,
  } = useLeaderboard();
  const {
    data: games,
    loading: gamesLoading,
    error: gamesError,
    refetch: gamesRefetch,
  } = useGameHistory();

  const loading = lbLoading || gamesLoading;
  const error = lbError || gamesError;

  if (loading) {
    return <LoadingSpinner message={t("common.loading")} />;
  }

  if (error) {
    return (
      <ErrorBanner
        message={error}
        variant="full"
        onRetry={() => {
          lbRefetch();
          gamesRefetch();
        }}
      />
    );
  }

  return (
    <div data-testid="leaderboard-page">
      <Breadcrumb
        items={[
          { label: t("nav.dashboard"), to: "/" },
          { label: "GoldFish", to: "/goldfish" },
          { label: t("leaderboard.pageTitle") },
        ]}
      />

      <h1 className="text-2xl font-bold text-white mb-6">
        {t("leaderboard.pageTitle")}
      </h1>

      {/* Deck Rankings */}
      <section className="mb-8">
        <h2 className="text-lg font-semibold text-slate-200 mb-3">
          {t("leaderboard.deckRankings")}
        </h2>
        <div className="rounded-lg border border-slate-700 bg-slate-800/40 p-4">
          <LeaderboardTable entries={leaderboard ?? []} t={t} />
        </div>
      </section>

      {/* Recent Games */}
      <section>
        <h2 className="text-lg font-semibold text-slate-200 mb-3">
          {t("leaderboard.recentGames")}
        </h2>
        <RecentGamesList games={games ?? []} t={t} />
      </section>
    </div>
  );
}
