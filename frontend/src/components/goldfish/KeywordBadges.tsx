/**
 * KeywordBadges — small colored pills showing active keyword abilities on a card.
 *
 * Max 3 visible + "+N" overflow badge.  Hover shows full keyword name + description.
 */

const KEYWORD_DESCRIPTIONS: Record<string, string> = {
  flying: "Can only be blocked by creatures with flying or reach",
  reach: "Can block creatures with flying",
  trample: "Excess combat damage is dealt to the defending player",
  first_strike: "Deals combat damage before creatures without first strike",
  double_strike: "Deals both first-strike and regular combat damage",
  deathtouch: "Any amount of damage this deals to a creature is enough to destroy it",
  lifelink: "Damage dealt also causes you to gain that much life",
  vigilance: "Attacking does not cause this creature to tap",
  menace: "Can only be blocked by two or more creatures",
  indestructible: "Cannot be destroyed by damage or effects that say 'destroy'",
  hexproof: "Cannot be the target of spells or abilities your opponents control",
};

const KEYWORD_CONFIG: Record<string, { label: string; color: string }> = {
  flying: { label: "Fly", color: "bg-sky-500" },
  reach: { label: "Rch", color: "bg-green-600" },
  trample: { label: "Trm", color: "bg-red-600" },
  first_strike: { label: "1st", color: "bg-yellow-500" },
  double_strike: { label: "Dbl", color: "bg-orange-500" },
  deathtouch: { label: "DT", color: "bg-purple-600" },
  lifelink: { label: "LL", color: "bg-emerald-500" },
  vigilance: { label: "Vig", color: "bg-blue-500" },
  menace: { label: "Men", color: "bg-rose-600" },
  indestructible: { label: "Ind", color: "bg-amber-500" },
  hexproof: { label: "Hex", color: "bg-teal-500" },
};

const MAX_VISIBLE = 3;

interface KeywordBadgesProps {
  keywords: string[];
}

function formatKeywordName(keyword: string): string {
  return keyword
    .split("_")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

export default function KeywordBadges({ keywords }: KeywordBadgesProps) {
  if (!keywords || keywords.length === 0) return null;

  const visible = keywords.slice(0, MAX_VISIBLE);
  const overflow = keywords.length - MAX_VISIBLE;

  return (
    <div className="flex flex-wrap gap-0.5 mt-0.5" data-testid="keyword-badges">
      {visible.map((kw) => {
        const config = KEYWORD_CONFIG[kw];
        const label = config?.label ?? kw.slice(0, 3).toUpperCase();
        const color = config?.color ?? "bg-gray-600";
        const fullName = formatKeywordName(kw);
        const description = KEYWORD_DESCRIPTIONS[kw] ?? fullName;
        const tooltipText = `${fullName} — ${description}`;

        return (
          <span
            key={kw}
            className={`${color} text-white text-[8px] leading-tight px-1 rounded font-semibold`}
            title={tooltipText}
            data-testid={`keyword-badge-${kw}`}
          >
            {label}
          </span>
        );
      })}
      {overflow > 0 && (
        <span
          className="bg-gray-600 text-white text-[8px] leading-tight px-1 rounded font-semibold"
          title={keywords
            .slice(MAX_VISIBLE)
            .map((kw) => formatKeywordName(kw))
            .join(", ")}
          data-testid="keyword-overflow"
        >
          +{overflow}
        </span>
      )}
    </div>
  );
}

export { KEYWORD_CONFIG, KEYWORD_DESCRIPTIONS };
