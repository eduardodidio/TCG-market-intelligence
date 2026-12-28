interface PhaseConfig {
  label: string;
  icon: string;
  color: string;
}

const PHASE_CONFIG: Record<string, PhaseConfig> = {
  untap:            { label: "Untap",      icon: "\u21BA",  color: "text-gray-400" },
  upkeep:           { label: "Upkeep",     icon: "\u23F0",  color: "text-yellow-400" },
  draw:             { label: "Draw",       icon: "\uD83C\uDCCF", color: "text-blue-400" },
  main1:            { label: "Main 1",     icon: "\u26A1",  color: "text-green-400" },
  combat_begin:     { label: "Combat",     icon: "\u2694\uFE0F", color: "text-red-400" },
  combat_attackers: { label: "Attackers",  icon: "\uD83D\uDDE1\uFE0F", color: "text-red-500" },
  combat_blockers:  { label: "Blockers",   icon: "\uD83D\uDEE1\uFE0F", color: "text-red-300" },
  combat_damage:    { label: "Damage",     icon: "\uD83D\uDCA5", color: "text-red-600" },
  combat_end:       { label: "End Combat", icon: "\uD83C\uDFC1", color: "text-red-200" },
  main2:            { label: "Main 2",     icon: "\u26A1",  color: "text-green-400" },
  end:              { label: "End Step",   icon: "\uD83C\uDF19", color: "text-purple-400" },
  cleanup:          { label: "Cleanup",    icon: "\uD83E\uDDF9", color: "text-gray-500" },
};

export const ALL_PHASES = Object.keys(PHASE_CONFIG);

interface PhaseIndicatorProps {
  phase: string;
  manaPoolEmpty?: boolean;
}

export default function PhaseIndicator({ phase, manaPoolEmpty }: PhaseIndicatorProps) {
  const config = PHASE_CONFIG[phase] || { label: phase, icon: "?", color: "text-gray-400" };

  return (
    <div
      className="inline-flex items-center gap-1.5 sm:gap-2 px-2 sm:px-3 py-1 sm:py-1.5 rounded-full bg-slate-800 dark:bg-slate-800 border border-slate-700"
      data-testid="phase-indicator"
    >
      <span className={config.color} data-testid="phase-icon" aria-hidden="true">
        {config.icon}
      </span>
      <span className="text-xs sm:text-sm font-medium text-slate-200" data-testid="phase-label">
        {config.label}
      </span>
      {manaPoolEmpty && (
        <span
          className="text-[10px] sm:text-xs text-amber-400"
          title="Mana pool emptied"
          data-testid="mana-drain"
        >
          {"\uD83D\uDCA7\u2192\u2205"}
        </span>
      )}
    </div>
  );
}
