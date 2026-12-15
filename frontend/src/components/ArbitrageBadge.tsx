import { useTranslation } from "react-i18next";
import { useCurrency } from "../hooks/useCurrency";
import { formatCurrency } from "../utils/format";

interface ArbitrageBadgeProps {
  mypPrice: number | null;
  tcgPrice: number | null;
}

/**
 * Shows the best price source (MYP vs TCG) and gap percentage.
 * - Both prices: "Best: MYP -X%" or "Best: TCG -X%" (green)
 * - One price: "MYP only" or "TCG only" (gray)
 * - No prices: renders nothing
 */
export function ArbitrageBadge({ mypPrice, tcgPrice }: ArbitrageBadgeProps) {
  const { t } = useTranslation();
  const { currency } = useCurrency();

  if (mypPrice == null && tcgPrice == null) {
    return null;
  }

  if (mypPrice != null && tcgPrice != null) {
    const best = mypPrice <= tcgPrice ? "MYP" : "TCG";
    const higher = Math.max(mypPrice, tcgPrice);
    const gapPct = higher > 0 ? (((higher - Math.min(mypPrice, tcgPrice)) / higher) * 100).toFixed(1) : "0.0";

    return (
      <span
        className="inline-flex items-center gap-1 text-xs font-medium text-green-400 bg-green-400/10 px-1.5 py-0.5 rounded"
        data-testid="arbitrage-badge"
        title={t("arbitrage.tooltip", {
          myp: formatCurrency(mypPrice, currency),
          tcg: formatCurrency(tcgPrice, currency),
          defaultValue: "MYP: {{myp}} | TCG: {{tcg}}",
        })}
      >
        {t("arbitrage.best", {
          source: best,
          gap: gapPct,
          defaultValue: "Best: {{source}} -{{gap}}%",
        })}
      </span>
    );
  }

  // Only one price source
  const source = mypPrice != null ? "MYP" : "TCG";
  return (
    <span
      className="inline-flex items-center text-xs text-slate-400 bg-slate-700/50 px-1.5 py-0.5 rounded"
      data-testid="arbitrage-badge"
    >
      {t("arbitrage.sourceOnly", {
        source,
        defaultValue: "{{source}} only",
      })}
    </span>
  );
}
