import { useTranslation } from "react-i18next";
import type { CombatState, CardInstance } from "../../api/duel";
import CardToken from "./CardToken";

interface CombatZoneProps {
  combat: CombatState | null;
  /** All cards on the active player's battlefield (to resolve attacker names). */
  playerBattlefield: CardInstance[];
  /** All cards on the opponent's battlefield (to resolve blocker names). */
  opponentBattlefield: CardInstance[];
}

export default function CombatZone({
  combat,
  playerBattlefield,
  opponentBattlefield,
}: CombatZoneProps) {
  const { t } = useTranslation();

  if (!combat || combat.attackers.length === 0) return null;

  const attackerCards = combat.attackers
    .map((id) => playerBattlefield.find((c) => c.instance_id === id))
    .filter(Boolean) as CardInstance[];

  // Resolve blocker cards
  const blockerEntries = Object.entries(combat.blockers);

  return (
    <div
      className={`
        rounded-xl border-2 p-2 my-1
        ${combat.damage_dealt
          ? "border-red-500/70 bg-red-900/20"
          : "border-amber-500/50 bg-amber-900/10"
        }
      `}
      data-testid="combat-zone"
    >
      <div className="flex items-center justify-between mb-1">
        <span className="text-[10px] uppercase tracking-wider text-amber-400 font-semibold">
          {t("duel.combatZone")}
        </span>
        {combat.damage_dealt && (
          <span className="text-[10px] text-red-400 font-bold animate-pulse" data-testid="damage-flash">
            {t("duel.damageDealt")}
          </span>
        )}
      </div>

      {/* Attackers */}
      <div className="mb-1">
        <span className="text-[9px] text-amber-300 uppercase">
          {t("duel.attackers")} ({attackerCards.length})
        </span>
        <div className="flex flex-wrap gap-1 mt-0.5">
          {attackerCards.map((card) => (
            <div key={card.instance_id} className="relative">
              <CardToken card={card} size="sm" draggable={false} />
              <div className="absolute -bottom-1 left-1/2 -translate-x-1/2 text-amber-400 text-[10px]">
                &#x2694;
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Blockers */}
      {blockerEntries.length > 0 && (
        <div>
          <span className="text-[9px] text-blue-300 uppercase">
            {t("duel.blockers")}
          </span>
          <div className="flex flex-wrap gap-1 mt-0.5">
            {blockerEntries.map(([attackerId, blockerIds]) => (
              <div key={attackerId} className="flex items-center gap-0.5">
                {blockerIds.map((bid) => {
                  const blocker = opponentBattlefield.find(
                    (c) => c.instance_id === bid,
                  );
                  return blocker ? (
                    <CardToken
                      key={bid}
                      card={blocker}
                      size="sm"
                      draggable={false}
                    />
                  ) : null;
                })}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
