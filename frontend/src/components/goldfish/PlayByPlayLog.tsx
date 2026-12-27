import type { ReactNode } from "react";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import type { PlayByPlayEntry } from "../../api/arena";
import { KEYWORD_CONFIG } from "./KeywordBadges";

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

/** Build a regex matching any known keyword name (longest first). */
const KEYWORD_NAMES = Object.keys(KEYWORD_CONFIG).sort(
  (a, b) => b.length - a.length,
);
const KEYWORD_RE = new RegExp(
  `\\b(${KEYWORD_NAMES.map((k) => k.replace("_", "[_ ]")).join("|")})\\b`,
  "gi",
);

/**
 * Render description text, wrapping known keyword names in colored spans.
 */
function renderDescription(text: string): (string | ReactNode)[] {
  const parts: (string | ReactNode)[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  KEYWORD_RE.lastIndex = 0;
  while ((match = KEYWORD_RE.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const raw = match[1];
    const normalised = raw.toLowerCase().replace(/ /g, "_");
    const cfg = KEYWORD_CONFIG[normalised];
    const color = cfg ? cfg.color.replace("bg-", "text-") : "text-gray-400";
    parts.push(
      <span key={match.index} className={`font-semibold ${color}`} data-testid="keyword-highlight">
        {raw}
      </span>,
    );
    lastIndex = KEYWORD_RE.lastIndex;
  }
  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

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
            <span className="text-gray-300">{renderDescription(entry.description)}</span>
          </div>
        );
      })}
      <div ref={endRef} />
    </div>
  );
}
