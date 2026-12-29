import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { DuelPlayerState } from "../../api/duel";
import CardToken from "./CardToken";
import PlaymatZone from "./PlaymatZone";

interface OpponentBoardProps {
  player: DuelPlayerState;
  playerName: string;
}

export default function OpponentBoard({ player, playerName }: OpponentBoardProps) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);

  const lands = player.battlefield.filter((c) => c.is_land);
  const creatures = player.battlefield.filter(
    (c) => !c.is_land && c.type_line?.match(/creature/i),
  );
  const others = player.battlefield.filter(
    (c) => !c.is_land && !c.type_line?.match(/creature/i),
  );

  // Compute total power of creatures for mobile summary
  const totalPower = creatures.reduce((sum, c) => {
    const p = Number(c.power);
    return sum + (Number.isFinite(p) ? p : 0);
  }, 0);

  return (
    <div className="bg-gray-900/60 rounded-xl p-2 border border-gray-700/50" data-testid="opponent-board">
      {/* Header: name, life, library */}
      <div className="flex items-center justify-between mb-2 px-1">
        <div className="flex items-center gap-2">
          <span className="text-sm font-bold text-red-400">{playerName}</span>
          <span className="text-xs text-gray-400">({t("duel.opponent")})</span>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="bg-red-900/60 px-2 py-0.5 rounded text-sm font-bold text-red-300" data-testid="opponent-life">
            {player.life}
          </span>
          <span className="text-blue-300" data-testid="opponent-library">
            {t("duel.library")}: {player.library_count}
          </span>
          {player.poison > 0 && (
            <span className="text-green-400">
              {t("duel.poison")}: {player.poison}
            </span>
          )}
        </div>
      </div>

      {/* Mobile summary (collapsed view) */}
      <div className="sm:hidden" data-testid="opponent-summary">
        <button
          onClick={() => setExpanded(!expanded)}
          className="w-full flex items-center justify-between px-2 py-1.5 min-h-[44px] text-xs text-gray-300 bg-gray-800/60 rounded-lg"
          data-testid="opponent-expand-toggle"
        >
          <span>
            {creatures.length} {t("duel.creatures")} ({totalPower} {t("duel.power")})
            {" / "}
            {others.length} {t("duel.other")}
            {" / "}
            {lands.length} {t("duel.lands")}
          </span>
          <span className="text-gray-500">{expanded ? "\u25B2" : "\u25BC"}</span>
        </button>
      </div>

      {/* Full board — always visible on desktop, expandable on mobile */}
      <div className={`${expanded ? "block" : "hidden"} sm:block`} data-testid="opponent-board-detail">
        {/* Commander zone */}
        {player.command_zone.length > 0 && (
          <PlaymatZone
            zoneName="opponent-command"
            label={t("duel.commandZone")}
            compact
            count={player.command_zone.length}
          >
            {player.command_zone.map((card) => (
              <CardToken key={card.instance_id} card={card} size="sm" draggable={false} />
            ))}
          </PlaymatZone>
        )}

        {/* Battlefield */}
        <div className="mt-1">
          <PlaymatZone
            zoneName="opponent-battlefield"
            label={t("duel.battlefield")}
            count={player.battlefield.length}
            compact
          >
            <div className="w-full space-y-1">
              {creatures.length > 0 && (
                <div>
                  <span className="text-[9px] text-gray-500 uppercase">
                    {t("duel.creatures")}
                  </span>
                  <div className="flex flex-wrap gap-0.5 mt-0.5">
                    {creatures.map((card) => (
                      <CardToken
                        key={card.instance_id}
                        card={card}
                        size="sm"
                        draggable={false}
                      />
                    ))}
                  </div>
                </div>
              )}
              {others.length > 0 && (
                <div>
                  <span className="text-[9px] text-gray-500 uppercase">
                    {t("duel.other")}
                  </span>
                  <div className="flex flex-wrap gap-0.5 mt-0.5">
                    {others.map((card) => (
                      <CardToken
                        key={card.instance_id}
                        card={card}
                        size="sm"
                        draggable={false}
                      />
                    ))}
                  </div>
                </div>
              )}
              {/* Lands: count-only indicator (no board) */}
              {lands.length > 0 && (
                <div className="flex items-center gap-2 mt-1 px-1">
                  <span className="text-[10px] text-gray-500 uppercase font-semibold">
                    {t("duel.lands")}:
                  </span>
                  <span className="text-xs text-gray-400">{lands.length}</span>
                  <span className="text-[9px] text-gray-600">
                    ({lands.filter(c => c.tapped).length} tapped)
                  </span>
                </div>
              )}
            </div>
          </PlaymatZone>
        </div>

        {/* Hand count (face-down cards) */}
        <div className="mt-1 flex items-center gap-1 px-1" data-testid="opponent-hand">
          <span className="text-[10px] uppercase tracking-wider text-gray-400 font-semibold">
            {t("duel.hand")}:
          </span>
          <div className="flex gap-0.5">
            {Array.from({ length: player.hand_count }).map((_, i) => (
              <div
                key={i}
                className="w-8 h-11 bg-blue-900 rounded border border-blue-700 flex items-center justify-center"
                data-testid="face-down-card"
              >
                <span className="text-[8px] text-blue-400">?</span>
              </div>
            ))}
          </div>
          <span className="text-[10px] text-gray-500 ml-1" data-testid="opponent-hand-count">
            ({player.hand_count})
          </span>
        </div>
      </div>
    </div>
  );
}
