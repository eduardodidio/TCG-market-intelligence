import { apiPost } from "./client";

export interface CardStat {
  name: string;
  times_drawn: number;
  times_cast: number;
  cast_rate: number;
  avg_turn_cast: number;
  times_in_opening: number;
}

export interface HandQualityBucket {
  quality_min: number;
  quality_max: number;
  count: number;
  percentage: number;
}

export interface SampleHand {
  cards: string[];
  quality: number;
  land_count: number;
  mulligans: number;
}

export interface AdvancedGoldfishResult {
  deck_id: number;
  total_simulations: number;
  total_turns: number;
  opening_hand_quality: number;
  mana_screw_rate: number;
  mana_flood_rate: number;
  avg_mana_by_turn: number[];
  avg_spells_cast_by_turn: number[];
  avg_castable_by_turn: number[];
  avg_cards_in_hand_by_turn: number[];
  land_drop_rate_by_turn: number[];
  color_castability: Record<string, number>;
  avg_mulligans: number;
  mulligan_rate: number;
  card_stats: CardStat[];
  hand_quality_distribution: HandQualityBucket[];
  ramp_on_curve_rate: number;
  sample_hands: SampleHand[];
}

export async function runAdvancedGoldfish(
  deckId: number,
  numSimulations = 1000,
  turns = 10
): Promise<AdvancedGoldfishResult | null> {
  try {
    const params = new URLSearchParams({
      num_simulations: String(numSimulations),
      turns: String(turns),
    });
    const resp = await apiPost<AdvancedGoldfishResult>(
      `/decks/${deckId}/goldfish-advanced?${params}`,
      {}
    );
    return resp?.data ?? null;
  } catch {
    return null;
  }
}
