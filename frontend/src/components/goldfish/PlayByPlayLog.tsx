import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import type { PlayByPlayEntry } from "../../api/arena";

interface PlayByPlayLogProps {
  entries: PlayByPlayEntry[];
}

const PLAYER_COLORS = [
  "text-blue-400 border-blue-600/40",
  "text-red-400 border-red-600/40",
];

const TURN_BADGE_COLORS = [
  "bg-blue-900/60 text-blue-300",
  "bg-red-900/60 text-red-300",
];

export default function PlayByPlayLog({ entries }: PlayByPlayLogProps) {
  const { t } = useTranslation();
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [entries.length]);

  if (entries.length === 0) {
    return (
      <div className="text-gray-500 text-sm text-center py-4" data-testid="play-by-play-empty">
        {t("arena.noEntries")}
      </div>
    );
  }

  return (
    <div
      className="max-h-[400px] overflow-y-auto space-y-1 pr-1"
      data-testid="play-by-play-log"
    >
      {entries.map((entry, idx) => {
        const pIdx = entry.player;
        const colorClass = PLAYER_COLORS[pIdx] ?? PLAYER_COLORS[0];
        const badgeClass = TURN_BADGE_COLORS[pIdx] ?? TURN_BADGE_COLORS[0];

        return (
          <div
            key={idx}
            className={`flex items-start gap-2 text-[12px] pl-2 border-l-2 ${colorClass}`}
            data-testid="play-by-play-entry"
          >
            <span
              className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-semibold flex-shrink-0 ${badgeClass}`}
            >
              T{entry.turn}
            </span>
            <span className="font-medium flex-shrink-0">
              {entry.player_name}
            </span>
            <span className="text-gray-300">{entry.description}</span>
          </div>
        );
      })}
      <div ref={endRef} />
    </div>
  );
}
