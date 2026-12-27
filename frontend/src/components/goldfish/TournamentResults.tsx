import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import type { TournamentResult } from "../../api/arena";

interface TournamentResultsProps {
  result: TournamentResult;
}

type SortKey = "rank" | "wins" | "losses" | "win_rate" | "avg_kill_turn";

export default function TournamentResults({ result }: TournamentResultsProps) {
  const { t } = useTranslation();
  const [sortKey, setSortKey] = useState<SortKey>("rank");
  const [sortAsc, setSortAsc] = useState(true);

  // Standings sorted by win_rate desc by default (rank order)
  const rankedStandings = useMemo(() => {
    const ranked = [...result.standings].sort(
      (a, b) => b.win_rate - a.win_rate,
    );
    return ranked.map((s, i) => ({ ...s, rank: i + 1 }));
  }, [result.standings]);

  const sortedStandings = useMemo(() => {
    const copy = [...rankedStandings];
    copy.sort((a, b) => {
      let cmp = 0;
      switch (sortKey) {
        case "rank":
          cmp = a.rank - b.rank;
          break;
        case "wins":
          cmp = a.wins - b.wins;
          break;
        case "losses":
          cmp = a.losses - b.losses;
          break;
        case "win_rate":
          cmp = a.win_rate - b.win_rate;
          break;
        case "avg_kill_turn":
          cmp = a.avg_kill_turn - b.avg_kill_turn;
          break;
      }
      return sortAsc ? cmp : -cmp;
    });
    return copy;
  }, [rankedStandings, sortKey, sortAsc]);

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortAsc(!sortAsc);
    } else {
      setSortKey(key);
      setSortAsc(key === "rank");
    }
  };

  const headerBtn = (key: SortKey, label: string) => (
    <button
      className="font-semibold hover:text-amber-400 transition-colors"
      onClick={() => handleSort(key)}
    >
      {label} {sortKey === key ? (sortAsc ? "\u25B2" : "\u25BC") : ""}
    </button>
  );

  // Build matchup lookup: key = "a-b" => { wins_a, wins_b }
  const matchupMap = useMemo(() => {
    const map: Record<string, { wins_a: number; wins_b: number }> = {};
    for (const m of result.matchups) {
      map[`${m.deck_a_idx}-${m.deck_b_idx}`] = {
        wins_a: m.wins_a,
        wins_b: m.wins_b,
      };
    }
    return map;
  }, [result.matchups]);

  const getMatchup = (rowIdx: number, colIdx: number) => {
    if (rowIdx === colIdx) return null;
    const key = `${rowIdx}-${colIdx}`;
    const rev = `${colIdx}-${rowIdx}`;
    if (matchupMap[key]) {
      return { wins: matchupMap[key].wins_a, losses: matchupMap[key].wins_b };
    }
    if (matchupMap[rev]) {
      return { wins: matchupMap[rev].wins_b, losses: matchupMap[rev].wins_a };
    }
    return null;
  };

  return (
    <div className="space-y-6" data-testid="tournament-results">
      {/* Standings table */}
      <div>
        <h3 className="text-sm font-bold text-amber-400 uppercase tracking-wider mb-2">
          {t("arena.standings")}
        </h3>
        <div className="overflow-x-auto">
          <table
            className="w-full text-sm text-left"
            data-testid="standings-table"
          >
            <thead className="text-xs text-gray-400 uppercase border-b border-gray-700">
              <tr>
                <th className="px-3 py-2">
                  {headerBtn("rank", "#")}
                </th>
                <th className="px-3 py-2">{t("arena.deck")}</th>
                <th className="px-3 py-2 text-center">
                  {headerBtn("wins", t("arena.wins"))}
                </th>
                <th className="px-3 py-2 text-center">
                  {headerBtn("losses", t("arena.losses"))}
                </th>
                <th className="px-3 py-2 text-center">
                  {headerBtn("win_rate", t("arena.winPct"))}
                </th>
                <th className="px-3 py-2 text-center">
                  {headerBtn("avg_kill_turn", t("arena.avgKillTurn"))}
                </th>
              </tr>
            </thead>
            <tbody>
              {sortedStandings.map((s) => {
                const isWinner = s.rank === 1;
                return (
                  <tr
                    key={s.deck_idx}
                    className={`border-b border-gray-800 ${
                      isWinner
                        ? "bg-amber-900/20 border-l-2 border-l-amber-400"
                        : ""
                    }`}
                    data-testid={`standing-row-${s.deck_idx}`}
                  >
                    <td className="px-3 py-2 font-bold text-gray-300">
                      {isWinner ? (
                        <span className="text-amber-400" data-testid="winner-badge">
                          {s.rank}
                        </span>
                      ) : (
                        s.rank
                      )}
                    </td>
                    <td className="px-3 py-2 font-medium text-white">
                      {s.deck_name}
                    </td>
                    <td className="px-3 py-2 text-center text-green-400">
                      {s.wins}
                    </td>
                    <td className="px-3 py-2 text-center text-red-400">
                      {s.losses}
                    </td>
                    <td className="px-3 py-2 text-center">
                      {(s.win_rate * 100).toFixed(0)}%
                    </td>
                    <td className="px-3 py-2 text-center text-gray-400">
                      {s.avg_kill_turn > 0 ? s.avg_kill_turn.toFixed(1) : "-"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Matchup matrix */}
      <div>
        <h3 className="text-sm font-bold text-amber-400 uppercase tracking-wider mb-2">
          {t("arena.matchups")}
        </h3>
        <div className="overflow-x-auto">
          <table
            className="text-xs text-center"
            data-testid="matchup-matrix"
          >
            <thead>
              <tr>
                <th className="px-2 py-1" />
                {result.deck_names.map((name, i) => (
                  <th
                    key={i}
                    className="px-2 py-1 text-gray-300 font-medium max-w-[100px] truncate"
                    title={name}
                  >
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.deck_names.map((rowName, rowIdx) => (
                <tr key={rowIdx}>
                  <td className="px-2 py-1 text-left text-gray-300 font-medium max-w-[100px] truncate" title={rowName}>
                    {rowName}
                  </td>
                  {result.deck_names.map((_colName, colIdx) => {
                    if (rowIdx === colIdx) {
                      return (
                        <td
                          key={colIdx}
                          className="px-2 py-1 bg-gray-800/50 text-gray-600"
                          data-testid={`matchup-cell-${rowIdx}-${colIdx}`}
                        >
                          -
                        </td>
                      );
                    }

                    const mu = getMatchup(rowIdx, colIdx);
                    if (!mu) {
                      return (
                        <td
                          key={colIdx}
                          className="px-2 py-1 text-gray-600"
                          data-testid={`matchup-cell-${rowIdx}-${colIdx}`}
                        >
                          -
                        </td>
                      );
                    }

                    const isPositive = mu.wins > mu.losses;
                    const isEven = mu.wins === mu.losses;
                    const bgClass = isPositive
                      ? "bg-green-900/30 text-green-400"
                      : isEven
                        ? "bg-gray-800/50 text-gray-400"
                        : "bg-red-900/30 text-red-400";

                    return (
                      <td
                        key={colIdx}
                        className={`px-2 py-1 font-medium ${bgClass}`}
                        data-testid={`matchup-cell-${rowIdx}-${colIdx}`}
                      >
                        {mu.wins}-{mu.losses}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Total games footer */}
      <div className="text-xs text-gray-500 text-center">
        {t("arena.totalGames", { count: result.total_games })}
      </div>
    </div>
  );
}
