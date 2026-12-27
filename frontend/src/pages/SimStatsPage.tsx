import { useCallback, useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import {
  runAdvancedGoldfish,
  type AdvancedGoldfishResult,
} from "../api/goldfishStats";

const COLOR_MAP: Record<string, string> = {
  W: "#F9FAF4",
  U: "#0E68AB",
  B: "#150B00",
  R: "#D3202A",
  G: "#00733E",
  C: "#B0A8A0",
};

const COLOR_LABEL: Record<string, string> = {
  W: "White",
  U: "Blue",
  B: "Black",
  R: "Red",
  G: "Green",
  C: "Colorless",
};

function GaugeBar({
  label,
  value,
  color,
  suffix = "%",
}: {
  label: string;
  value: number;
  color: string;
  suffix?: string;
}) {
  const pct = Math.min(value * 100, 100);
  return (
    <div className="mb-3">
      <div className="flex justify-between text-sm mb-1">
        <span className="text-gray-300">{label}</span>
        <span className="font-mono text-white">
          {(value * 100).toFixed(1)}
          {suffix}
        </span>
      </div>
      <div className="h-3 bg-gray-700 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${pct}%`, backgroundColor: color }}
        />
      </div>
    </div>
  );
}

export default function SimStatsPage() {
  const { deckId } = useParams<{ deckId: string }>();
  const navigate = useNavigate();
  const [result, setResult] = useState<AdvancedGoldfishResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sims, setSims] = useState(1000);
  const [turns, setTurns] = useState(10);

  const runSim = useCallback(async () => {
    if (!deckId) return;
    setLoading(true);
    setError(null);
    const data = await runAdvancedGoldfish(Number(deckId), sims, turns);
    if (data) {
      setResult(data);
    } else {
      setError("Failed to run simulation");
    }
    setLoading(false);
  }, [deckId, sims, turns]);

  useEffect(() => {
    runSim();
  }, []);

  // Turn data for charts
  const turnChartData = result
    ? result.avg_mana_by_turn.map((mana, i) => ({
        turn: `T${i + 1}`,
        mana,
        spells: result.avg_spells_cast_by_turn[i],
        castable: result.avg_castable_by_turn[i],
        hand: result.avg_cards_in_hand_by_turn[i],
        landDrop: result.land_drop_rate_by_turn[i] * 100,
      }))
    : [];

  const handDistData = result
    ? result.hand_quality_distribution.map((b) => ({
        range: `${(b.quality_min * 100).toFixed(0)}-${(b.quality_max * 100).toFixed(0)}%`,
        count: b.count,
        pct: b.percentage * 100,
      }))
    : [];

  const colorData = result
    ? Object.entries(result.color_castability).map(([color, rate]) => ({
        name: COLOR_LABEL[color] || color,
        value: Math.round(rate * 100),
        color: COLOR_MAP[color] || "#888",
      }))
    : [];

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      {/* Header */}
      <div className="bg-gray-900/80 backdrop-blur border-b border-gray-700 px-4 py-3 flex items-center gap-4">
        <button
          onClick={() => navigate(-1)}
          className="text-gray-400 hover:text-white"
        >
          &larr; Back
        </button>
        <h1 className="text-lg font-bold">Monte Carlo Simulation</h1>
        <div className="ml-auto flex items-center gap-3">
          <label className="text-sm text-gray-400">
            Sims:
            <input
              type="number"
              value={sims}
              onChange={(e) =>
                setSims(Math.max(10, Math.min(10000, Number(e.target.value))))
              }
              className="w-20 ml-1 bg-gray-800 border border-gray-600 rounded px-2 py-1 text-white text-sm"
            />
          </label>
          <label className="text-sm text-gray-400">
            Turns:
            <input
              type="number"
              value={turns}
              onChange={(e) =>
                setTurns(Math.max(3, Math.min(20, Number(e.target.value))))
              }
              className="w-16 ml-1 bg-gray-800 border border-gray-600 rounded px-2 py-1 text-white text-sm"
            />
          </label>
          <button
            onClick={runSim}
            disabled={loading}
            className="px-4 py-1.5 bg-amber-600 hover:bg-amber-500 disabled:opacity-50 rounded text-sm font-medium"
          >
            {loading ? "Running..." : "Run Simulation"}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 text-red-400 text-center">{error}</div>
      )}

      {loading && !result && (
        <div className="flex items-center justify-center h-64">
          <div className="text-amber-400 animate-pulse text-lg">
            Simulating {sims} games...
          </div>
        </div>
      )}

      {result && (
        <div className="p-4 space-y-6 max-w-7xl mx-auto">
          {/* Summary cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
            <StatCard
              label="Simulations"
              value={result.total_simulations.toLocaleString()}
            />
            <StatCard
              label="Hand Quality"
              value={`${(result.opening_hand_quality * 100).toFixed(1)}%`}
            />
            <StatCard
              label="Mana Screw"
              value={`${(result.mana_screw_rate * 100).toFixed(1)}%`}
              color={result.mana_screw_rate > 0.2 ? "text-red-400" : "text-green-400"}
            />
            <StatCard
              label="Mana Flood"
              value={`${(result.mana_flood_rate * 100).toFixed(1)}%`}
              color={result.mana_flood_rate > 0.15 ? "text-red-400" : "text-green-400"}
            />
            <StatCard
              label="Avg Mulligans"
              value={result.avg_mulligans.toFixed(2)}
            />
            <StatCard
              label="Ramp by T2"
              value={`${(result.ramp_on_curve_rate * 100).toFixed(1)}%`}
              color={result.ramp_on_curve_rate > 0.3 ? "text-green-400" : "text-yellow-400"}
            />
          </div>

          {/* Gauges */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
              <h3 className="text-sm font-semibold text-gray-400 mb-3">
                Consistency Gauges
              </h3>
              <GaugeBar
                label="Mana Screw Rate"
                value={result.mana_screw_rate}
                color="#EF4444"
              />
              <GaugeBar
                label="Mana Flood Rate"
                value={result.mana_flood_rate}
                color="#3B82F6"
              />
              <GaugeBar
                label="Mulligan Rate"
                value={result.mulligan_rate}
                color="#F59E0B"
              />
              <GaugeBar
                label="Ramp on Curve (T1-2)"
                value={result.ramp_on_curve_rate}
                color="#10B981"
              />
            </div>

            {/* Color Castability */}
            <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
              <h3 className="text-sm font-semibold text-gray-400 mb-3">
                Color Castability
              </h3>
              {colorData.length > 0 ? (
                <div className="space-y-2">
                  {colorData.map((c) => (
                    <GaugeBar
                      key={c.name}
                      label={c.name}
                      value={c.value / 100}
                      color={c.color}
                    />
                  ))}
                </div>
              ) : (
                <p className="text-gray-500 text-sm">
                  No colored spells in deck
                </p>
              )}
            </div>
          </div>

          {/* Charts row */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Mana by turn */}
            <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
              <h3 className="text-sm font-semibold text-gray-400 mb-2">
                Available Mana by Turn
              </h3>
              <ResponsiveContainer width="100%" height={220}>
                <AreaChart data={turnChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                  <XAxis dataKey="turn" stroke="#666" fontSize={11} />
                  <YAxis stroke="#666" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#1a1a2e",
                      border: "1px solid #333",
                      borderRadius: 8,
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="mana"
                    stroke="#F59E0B"
                    fill="#F59E0B"
                    fillOpacity={0.3}
                    name="Avg Mana"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            {/* Spells cast by turn */}
            <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
              <h3 className="text-sm font-semibold text-gray-400 mb-2">
                Spells Cast per Turn
              </h3>
              <ResponsiveContainer width="100%" height={220}>
                <AreaChart data={turnChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                  <XAxis dataKey="turn" stroke="#666" fontSize={11} />
                  <YAxis stroke="#666" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#1a1a2e",
                      border: "1px solid #333",
                      borderRadius: 8,
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="spells"
                    stroke="#10B981"
                    fill="#10B981"
                    fillOpacity={0.3}
                    name="Avg Cast"
                  />
                  <Area
                    type="monotone"
                    dataKey="castable"
                    stroke="#6366F1"
                    fill="#6366F1"
                    fillOpacity={0.15}
                    name="Avg Castable"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            {/* Land drop consistency */}
            <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
              <h3 className="text-sm font-semibold text-gray-400 mb-2">
                Land Drop Consistency
              </h3>
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={turnChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                  <XAxis dataKey="turn" stroke="#666" fontSize={11} />
                  <YAxis
                    stroke="#666"
                    fontSize={11}
                    domain={[0, 100]}
                    tickFormatter={(v: number) => `${v}%`}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#1a1a2e",
                      border: "1px solid #333",
                      borderRadius: 8,
                    }}
                    formatter={(v: number) => `${v.toFixed(1)}%`}
                  />
                  <Bar dataKey="landDrop" name="Land Drop %" radius={[4, 4, 0, 0]}>
                    {turnChartData.map((entry, i) => (
                      <Cell
                        key={i}
                        fill={entry.landDrop > 80 ? "#10B981" : entry.landDrop > 50 ? "#F59E0B" : "#EF4444"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            {/* Hand quality distribution */}
            <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
              <h3 className="text-sm font-semibold text-gray-400 mb-2">
                Opening Hand Quality Distribution
              </h3>
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={handDistData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                  <XAxis dataKey="range" stroke="#666" fontSize={11} />
                  <YAxis stroke="#666" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#1a1a2e",
                      border: "1px solid #333",
                      borderRadius: 8,
                    }}
                  />
                  <Bar dataKey="count" name="Games" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Cards in hand chart */}
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <h3 className="text-sm font-semibold text-gray-400 mb-2">
              Cards in Hand by Turn
            </h3>
            <ResponsiveContainer width="100%" height={180}>
              <AreaChart data={turnChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                <XAxis dataKey="turn" stroke="#666" fontSize={11} />
                <YAxis stroke="#666" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#1a1a2e",
                    border: "1px solid #333",
                    borderRadius: 8,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="hand"
                  stroke="#EC4899"
                  fill="#EC4899"
                  fillOpacity={0.2}
                  name="Avg Cards"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          {/* Per-card stats table */}
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <h3 className="text-sm font-semibold text-gray-400 mb-3">
              Per-Card Statistics
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-gray-500 border-b border-gray-700">
                    <th className="text-left py-2 px-2">Card</th>
                    <th className="text-right py-2 px-2">Drawn</th>
                    <th className="text-right py-2 px-2">Cast</th>
                    <th className="text-right py-2 px-2">Cast Rate</th>
                    <th className="text-right py-2 px-2">Avg Turn</th>
                    <th className="text-right py-2 px-2">In Opening</th>
                  </tr>
                </thead>
                <tbody>
                  {result.card_stats.map((cs) => (
                    <tr
                      key={cs.name}
                      className="border-b border-gray-800 hover:bg-gray-800/50"
                    >
                      <td className="py-1.5 px-2 text-white">{cs.name}</td>
                      <td className="py-1.5 px-2 text-right text-gray-300">
                        {cs.times_drawn}
                      </td>
                      <td className="py-1.5 px-2 text-right text-gray-300">
                        {cs.times_cast}
                      </td>
                      <td className="py-1.5 px-2 text-right">
                        <span
                          className={
                            cs.cast_rate > 0.6
                              ? "text-green-400"
                              : cs.cast_rate > 0.3
                                ? "text-yellow-400"
                                : "text-red-400"
                          }
                        >
                          {(cs.cast_rate * 100).toFixed(1)}%
                        </span>
                      </td>
                      <td className="py-1.5 px-2 text-right text-gray-300">
                        {cs.avg_turn_cast > 0
                          ? `T${cs.avg_turn_cast.toFixed(1)}`
                          : "-"}
                      </td>
                      <td className="py-1.5 px-2 text-right text-gray-300">
                        {cs.times_in_opening}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Sample hands */}
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <h3 className="text-sm font-semibold text-gray-400 mb-3">
              Sample Hands
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {result.sample_hands.map((hand, i) => (
                <div
                  key={i}
                  className="bg-gray-800 rounded-lg p-3 border border-gray-700"
                >
                  <div className="flex justify-between mb-2">
                    <span className="text-xs text-gray-400">
                      {i === 0 ? "Worst" : i === 1 ? "Median" : "Best"}
                    </span>
                    <span
                      className={`text-xs font-mono ${
                        hand.quality >= 0.7
                          ? "text-green-400"
                          : hand.quality >= 0.4
                            ? "text-yellow-400"
                            : "text-red-400"
                      }`}
                    >
                      Q:{(hand.quality * 100).toFixed(0)}%
                    </span>
                  </div>
                  <ul className="text-sm space-y-0.5">
                    {hand.cards.map((card, j) => (
                      <li key={j} className="text-gray-300">
                        {card}
                      </li>
                    ))}
                  </ul>
                  <div className="mt-2 text-xs text-gray-500">
                    {hand.land_count} lands
                    {hand.mulligans > 0 && ` | ${hand.mulligans} mull`}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function StatCard({
  label,
  value,
  color = "text-white",
}: {
  label: string;
  value: string;
  color?: string;
}) {
  return (
    <div className="bg-gray-900 rounded-xl p-3 border border-gray-800 text-center">
      <div className="text-xs text-gray-500 mb-1">{label}</div>
      <div className={`text-lg font-bold font-mono ${color}`}>{value}</div>
    </div>
  );
}
