import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import {
  useMatchupMatrix,
  useWinRateTrend,
} from "../api/duel";
import type {
  MatchupCell,
  DeckMetaScore,
} from "../api/duel";
import { Breadcrumb } from "../components/Breadcrumb";
import { EmptyState } from "../components/EmptyState";
import { ErrorBanner } from "../components/ErrorBanner";
import { LoadingSpinner } from "../components/LoadingSpinner";

// ---------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------

function cellColor(winRate: number): string {
  if (winRate > 60) {
    return "bg-emerald-600/40 text-emerald-300";
  }
  if (winRate < 40) {
    return "bg-red-600/40 text-red-300";
  }
  return "bg-slate-700/40 text-slate-300";
}

function metaScoreColor(score: number): string {
  if (score >= 70) return "text-emerald-400";
  if (score >= 40) return "text-yellow-400";
  return "text-red-400";
}

function getCell(
  cells: MatchupCell[],
  deckA: string,
  deckB: string,
): MatchupCell | undefined {
  return cells.find(
    (c) => c.deck_a_name === deckA && c.deck_b_name === deckB,
  );
}

function truncateName(name: string, max = 14): string {
  if (name.length <= max) return name;
  return name.slice(0, max - 1) + "\u2026";
}

// ---------------------------------------------------------------
// Heat Map Table
// ---------------------------------------------------------------

function HeatMapTable({
  deckNames,
  cells,
}: {
  deckNames: string[];
  cells: MatchupCell[];
}) {
  if (deckNames.length === 0) {
    return null;
  }

  return (
    <div
      className="overflow-x-auto"
      data-testid="matchup-heatmap"
    >
      <table className="text-xs text-center border-collapse">
        <thead>
          <tr>
            <th className="px-2 py-1 text-left text-slate-400">
              vs
            </th>
            {deckNames.map((name) => (
              <th
                key={name}
                className="px-2 py-1 text-slate-400
                  font-normal max-w-[100px] truncate"
                title={name}
              >
                {truncateName(name)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {deckNames.map((rowDeck) => (
            <tr key={rowDeck}>
              <td
                className="px-2 py-1 text-left text-slate-300
                  font-medium max-w-[120px] truncate
                  whitespace-nowrap"
                title={rowDeck}
              >
                {truncateName(rowDeck)}
              </td>
              {deckNames.map((colDeck) => {
                if (rowDeck === colDeck) {
                  return (
                    <td
                      key={colDeck}
                      className="px-2 py-1 bg-slate-800
                        text-slate-600"
                    >
                      —
                    </td>
                  );
                }
                const cell = getCell(cells, rowDeck, colDeck);
                if (!cell || cell.games === 0) {
                  return (
                    <td
                      key={colDeck}
                      className="px-2 py-1 text-slate-600"
                    >
                      -
                    </td>
                  );
                }
                return (
                  <td
                    key={colDeck}
                    className={`px-2 py-1 font-mono
                      ${cellColor(cell.win_rate_a)}`}
                    title={`${rowDeck} vs ${colDeck}: ${cell.wins_a}W-${cell.wins_b}L (${cell.games}g)`}
                  >
                    {cell.win_rate_a.toFixed(0)}%
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---------------------------------------------------------------
// Meta Scores Table
// ---------------------------------------------------------------

function MetaScoresTable({
  scores,
}: {
  scores: DeckMetaScore[];
}) {
  const sorted = [...scores].sort(
    (a, b) => b.meta_score - a.meta_score,
  );

  if (sorted.length === 0) {
    return null;
  }

  return (
    <div
      className="overflow-x-auto"
      data-testid="meta-scores-table"
    >
      <table className="w-full text-sm text-left">
        <thead>
          <tr className="border-b border-slate-700
            text-slate-400">
            <th className="px-3 py-2">#</th>
            <th className="px-3 py-2">Deck</th>
            <th className="px-3 py-2 text-center">W</th>
            <th className="px-3 py-2 text-center">L</th>
            <th className="px-3 py-2 text-center">
              Win Rate
            </th>
            <th className="px-3 py-2 text-center">
              Opponents
            </th>
            <th className="px-3 py-2 text-center">
              Meta Score
            </th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((s, idx) => (
            <tr
              key={s.deck_name}
              className="border-b border-slate-800
                hover:bg-slate-800/50"
              data-testid={`meta-row-${idx}`}
            >
              <td className="px-3 py-2 text-slate-400
                font-mono">
                {idx + 1}
              </td>
              <td className="px-3 py-2">
                {s.deck_id ? (
                  <Link
                    to={`/decks/${s.deck_id}`}
                    className="text-blue-400
                      hover:underline"
                  >
                    {s.deck_name}
                  </Link>
                ) : (
                  <span className="text-white">
                    {s.deck_name}
                  </span>
                )}
              </td>
              <td className="px-3 py-2 text-center
                text-emerald-400">
                {s.total_wins}
              </td>
              <td className="px-3 py-2 text-center
                text-red-400">
                {s.total_losses}
              </td>
              <td className="px-3 py-2 text-center">
                <span
                  className={`font-mono text-xs
                    ${s.win_rate > 60 ? "text-emerald-400" : s.win_rate < 40 ? "text-red-400" : "text-yellow-400"}`}
                >
                  {s.win_rate.toFixed(1)}%
                </span>
              </td>
              <td className="px-3 py-2 text-center
                text-slate-300">
                {s.unique_opponents_beaten}
              </td>
              <td className="px-3 py-2 text-center">
                <span
                  className={`font-bold
                    ${metaScoreColor(s.meta_score)}`}
                >
                  {s.meta_score.toFixed(1)}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---------------------------------------------------------------
// Win Rate Trend Chart
// ---------------------------------------------------------------

function WinRateTrendChart({
  deckName,
}: {
  deckName: string;
}) {
  const { data, loading, error } = useWinRateTrend(
    deckName,
  );

  if (loading) {
    return (
      <div className="h-48 flex items-center
        justify-center">
        <LoadingSpinner message="Loading trend..." />
      </div>
    );
  }

  if (error || !data) {
    return (
      <p className="text-sm text-slate-500 py-4">
        No trend data available for this deck.
      </p>
    );
  }

  const chartData = data.periods.map((period, i) => ({
    period,
    winRate: data.win_rates[i] ?? 0,
    games: data.game_counts[i] ?? 0,
  }));

  if (chartData.length === 0) {
    return (
      <p className="text-sm text-slate-500 py-4">
        No trend data available.
      </p>
    );
  }

  return (
    <div
      className="h-56"
      data-testid="win-rate-trend-chart"
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartData}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="#334155"
          />
          <XAxis
            dataKey="period"
            tick={{ fontSize: 11, fill: "#94a3b8" }}
          />
          <YAxis
            domain={[0, 100]}
            tick={{ fontSize: 11, fill: "#94a3b8" }}
            tickFormatter={(v: number) => `${v}%`}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "#1e293b",
              border: "1px solid #334155",
              borderRadius: "8px",
              color: "#e2e8f0",
            }}
            formatter={(
              value: number,
              name: string,
            ) => {
              if (name === "winRate") {
                return [`${value.toFixed(1)}%`, "Win Rate"];
              }
              return [value, "Games"];
            }}
          />
          <Line
            type="monotone"
            dataKey="winRate"
            stroke="#22d3ee"
            strokeWidth={2}
            dot={{ fill: "#22d3ee", r: 3 }}
            activeDot={{ r: 5 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

// ---------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------

export default function MatchupMatrixPage() {
  const { t } = useTranslation();
  const {
    data,
    loading,
    error,
    refetch,
  } = useMatchupMatrix();

  const [selectedDeck, setSelectedDeck] = useState("");

  if (loading) {
    return (
      <LoadingSpinner message={t("common.loading")} />
    );
  }

  if (error) {
    return (
      <ErrorBanner
        message={error}
        variant="full"
        onRetry={refetch}
      />
    );
  }

  const deckNames = data?.deck_names ?? [];
  const cells = data?.cells ?? [];
  const metaScores = data?.meta_scores ?? [];

  const isEmpty =
    deckNames.length === 0 && metaScores.length === 0;

  return (
    <div data-testid="matchup-matrix-page">
      <Breadcrumb
        items={[
          { label: t("nav.dashboard"), to: "/" },
          { label: "GoldFish", to: "/goldfish" },
          { label: "Matchups" },
        ]}
      />

      <h1 className="text-2xl font-bold text-white
        dark:text-white mb-6">
        Matchup Matrix
      </h1>

      {isEmpty ? (
        <EmptyState
          title="No matchup data yet"
          description="Play some duels or run arena battles to populate the matchup matrix."
        />
      ) : (
        <>
          {/* Heat Map */}
          <section className="mb-8">
            <h2 className="text-lg font-semibold
              text-slate-200 mb-3">
              Win Rate Heat Map
            </h2>
            <div className="rounded-lg border
              border-slate-700 bg-slate-800/40 p-4">
              <HeatMapTable
                deckNames={deckNames}
                cells={cells}
              />
            </div>
          </section>

          {/* Meta Scores */}
          <section className="mb-8">
            <h2 className="text-lg font-semibold
              text-slate-200 mb-3">
              Meta Rankings
            </h2>
            <div className="rounded-lg border
              border-slate-700 bg-slate-800/40 p-4">
              <MetaScoresTable scores={metaScores} />
            </div>
          </section>

          {/* Win Rate Trend */}
          <section className="mb-8">
            <h2 className="text-lg font-semibold
              text-slate-200 mb-3">
              Win Rate Trend
            </h2>
            <div className="rounded-lg border
              border-slate-700 bg-slate-800/40 p-4">
              <div className="mb-4">
                <label
                  htmlFor="deck-trend-select"
                  className="text-sm text-slate-400 mr-2"
                >
                  Select deck:
                </label>
                <select
                  id="deck-trend-select"
                  value={selectedDeck}
                  onChange={(e) =>
                    setSelectedDeck(e.target.value)
                  }
                  className="bg-slate-700 text-slate-200
                    border border-slate-600 rounded-md
                    px-3 py-1.5 text-sm
                    focus:ring-2 focus:ring-cyan-400
                    focus:outline-none"
                  data-testid="deck-trend-select"
                >
                  <option value="">
                    -- Choose a deck --
                  </option>
                  {deckNames.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>
              {selectedDeck ? (
                <WinRateTrendChart
                  deckName={selectedDeck}
                />
              ) : (
                <p className="text-sm text-slate-500 py-4">
                  Select a deck above to view its win rate
                  trend over time.
                </p>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
