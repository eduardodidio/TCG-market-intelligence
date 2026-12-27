import { useTranslation } from "react-i18next";
import KeywordBadges from "./KeywordBadges";

interface ReplayDecisionPanelProps {
  action: Record<string, unknown> | null;
  aiDecision: Record<string, unknown> | null;
}

function getActionColor(actionType: string | undefined): string {
  if (!actionType) return "border-gray-600";
  const lower = actionType.toLowerCase();
  if (lower.includes("cast") || lower.includes("play")) return "border-green-500";
  if (lower.includes("combat") || lower.includes("attack") || lower.includes("damage"))
    return "border-red-500";
  if (lower.includes("draw") || lower.includes("untap")) return "border-blue-500";
  return "border-gray-600";
}

export default function ReplayDecisionPanel({
  action,
  aiDecision,
}: ReplayDecisionPanelProps) {
  const { t } = useTranslation();

  const actionType = action?.action_type as string | undefined;
  const actionDesc =
    (action?.description as string) ??
    (action?.details as string) ??
    null;
  const cardName = (action?.card_name as string) ?? null;

  const aiReasoning = (aiDecision?.reasoning as string) ?? null;
  const aiAction = (aiDecision?.action as string) ?? null;
  const aiKeywords = (aiDecision?.keywords as string[]) ?? null;
  const aiCardName = (aiDecision?.card_name as string) ?? null;

  const borderColor = getActionColor(actionType);

  if (!action && !aiDecision) {
    return (
      <div
        className="bg-gray-900/60 rounded-lg p-3 border border-gray-700/50 text-center text-gray-500 text-sm"
        data-testid="decision-panel"
      >
        {t("replay.noAction")}
      </div>
    );
  }

  return (
    <div
      className={`bg-gray-900/60 rounded-lg p-3 border-l-4 ${borderColor} border border-gray-700/50`}
      data-testid="decision-panel"
    >
      {/* Action row */}
      {action && (
        <div className="mb-2">
          <span className="text-[10px] uppercase tracking-wider text-gray-400 font-semibold">
            {t("replay.action")}
          </span>
          <p className="text-sm text-white mt-0.5">
            {actionDesc || actionType || t("replay.unknownAction")}
          </p>
          {cardName && (
            <span className="text-xs text-amber-400">{cardName}</span>
          )}
        </div>
      )}

      {/* AI Decision row */}
      {aiDecision && (
        <div>
          <span className="text-[10px] uppercase tracking-wider text-purple-400 font-semibold">
            {t("replay.aiDecision")}
          </span>
          {aiCardName && (
            <div className="flex items-center gap-1.5 mt-0.5">
              <span className="text-xs text-amber-400">{aiCardName}</span>
              {aiKeywords && aiKeywords.length > 0 && (
                <KeywordBadges keywords={aiKeywords} />
              )}
            </div>
          )}
          <p className="text-sm text-purple-200 mt-0.5">
            {aiReasoning || aiAction || t("replay.noReasoning")}
          </p>
        </div>
      )}
    </div>
  );
}
