import { useTranslation } from "react-i18next";
import type { AIDecision } from "../../api/duel";

interface AuditEntry {
  turn: number;
  decisions: AIDecision[];
  combatResults: string[];
}

interface DuelAuditPanelProps {
  entries: AuditEntry[];
  onClear: () => void;
}

function decisionIcon(action: string): string {
  switch (action) {
    case "play_land": return "\uD83C\uDF3F";
    case "cast": return "\u2728";
    case "attack": return "\u2694\uFE0F";
    case "combat_damage": return "\uD83D\uDCA5";
    default: return "\u25B6";
  }
}

export default function DuelAuditPanel({ entries, onClear }: DuelAuditPanelProps) {
  const { t } = useTranslation();

  if (entries.length === 0) {
    return (
      <div data-testid="duel-audit-panel" className="text-center text-gray-500 text-xs py-4">
        {t("duel.noAiDecisions")}
      </div>
    );
  }

  return (
    <div data-testid="duel-audit-panel">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-xs font-bold text-purple-400 uppercase tracking-wider">
          {t("duel.aiAuditTrail")}
        </h3>
        <button
          onClick={onClear}
          className="text-[10px] text-gray-500 hover:text-gray-300"
        >
          {t("duel.clear")}
        </button>
      </div>

      {entries.map((entry, ei) => (
        <div key={ei} className="mb-3">
          <div className="text-[10px] text-purple-300 font-semibold mb-1">
            {t("duel.turnN", { n: entry.turn })}
          </div>
          {entry.decisions.map((d, di) => (
            <div
              key={di}
              className="text-[11px] text-gray-300 mb-1 pl-2 border-l-2 border-purple-700/40"
            >
              <span className="mr-1">{decisionIcon(d.action)}</span>
              <span className="text-white font-medium">{d.card_name || d.action}</span>
              {d.reasoning && (
                <span className="text-gray-400 ml-1">— {d.reasoning}</span>
              )}
            </div>
          ))}
          {entry.combatResults.length > 0 && (
            <div className="mt-1">
              {entry.combatResults.map((r, ri) => (
                <div
                  key={ri}
                  className="text-[10px] text-red-300 pl-2 border-l-2 border-red-700/40"
                >
                  {r}
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
