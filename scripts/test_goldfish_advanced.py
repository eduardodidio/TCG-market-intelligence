"""Quick test of the advanced goldfish simulator."""

import random
import time

from src.decks.goldfish_advanced import simulate_advanced

cards = [
    {
        "name_en": "Lathliss, Dragon Queen",
        "quantity": 1,
        "mana_cost": "{4}{R}{R}",
        "type_line": "Legendary Creature - Dragon",
    },
    {
        "name_en": "Terror of the Peaks",
        "quantity": 1,
        "mana_cost": "{3}{R}{R}",
        "type_line": "Creature - Dragon",
    },
    {
        "name_en": "Goldspan Dragon",
        "quantity": 1,
        "mana_cost": "{3}{R}{R}",
        "type_line": "Creature - Dragon",
    },
    {
        "name_en": "Scourge of Valkas",
        "quantity": 1,
        "mana_cost": "{2}{R}{R}{R}",
        "type_line": "Creature - Dragon",
    },
    {
        "name_en": "Dragonspeaker Shaman",
        "quantity": 1,
        "mana_cost": "{1}{R}{R}",
        "type_line": "Creature - Human Barbarian",
    },
    {"name_en": "Sol Ring", "quantity": 1, "mana_cost": "{1}", "type_line": "Artifact"},
    {"name_en": "Arcane Signet", "quantity": 1, "mana_cost": "{2}", "type_line": "Artifact"},
    {"name_en": "Lightning Bolt", "quantity": 1, "mana_cost": "{R}", "type_line": "Instant"},
    {"name_en": "Chaos Warp", "quantity": 1, "mana_cost": "{2}{R}", "type_line": "Instant"},
    {"name_en": "Dragon Tempest", "quantity": 1, "mana_cost": "{1}{R}", "type_line": "Enchantment"},
    {"name_en": "Mountain", "quantity": 25, "type_line": "Basic Land - Mountain"},
    {"name_en": "Castle Embereth", "quantity": 1, "type_line": "Land"},
    {"name_en": "Cavern of Souls", "quantity": 1, "type_line": "Land"},
]

print("Running 1000 simulations (10 turns)...")
start = time.time()
result = simulate_advanced(cards, num_simulations=1000, turns=10, rng=random.Random(42))
elapsed = time.time() - start

print(f"Done in {elapsed:.2f}s")
print("\n--- SUMMARY ---")
print(f"Simulations: {result.total_simulations}")
print(f"Opening Hand Quality: {result.opening_hand_quality:.1%}")
print(f"Mana Screw Rate: {result.mana_screw_rate:.1%}")
print(f"Mana Flood Rate: {result.mana_flood_rate:.1%}")
print(f"Avg Mulligans: {result.avg_mulligans}")
print(f"Mulligan Rate: {result.mulligan_rate:.1%}")
print(f"Ramp on Curve (T1-2): {result.ramp_on_curve_rate:.1%}")

print("\n--- MANA BY TURN ---")
for i, m in enumerate(result.avg_mana_by_turn):
    print(f"  T{i+1}: {m:.1f} mana")

print("\n--- SPELLS CAST BY TURN ---")
for i, s in enumerate(result.avg_spells_cast_by_turn):
    print(f"  T{i+1}: {s:.2f} avg spells")

print("\n--- LAND DROP RATE ---")
for i, r in enumerate(result.land_drop_rate_by_turn):
    print(f"  T{i+1}: {r:.1%}")

print("\n--- COLOR CASTABILITY ---")
for color, rate in result.color_castability.items():
    print(f"  {color}: {rate:.1%}")

print("\n--- HAND QUALITY DISTRIBUTION ---")
for b in result.hand_quality_distribution:
    pct = b["percentage"] * 100
    bar = "#" * int(pct / 2)
    print(f"  {b['quality_min']:.0%}-{b['quality_max']:.0%}: {bar} {pct:.1f}%")

print("\n--- PER-CARD STATS (top 5) ---")
for cs in result.card_stats[:5]:
    print(
        f"  {cs['name']}: cast={cs['cast_rate']:.1%},"
        f" avg T{cs['avg_turn_cast']:.1f}, drawn={cs['times_drawn']}"
    )

print("\n--- SAMPLE HANDS ---")
labels = ["Worst", "Median", "Best"]
for i, sh in enumerate(result.sample_hands):
    print(
        f"  {labels[i]} (Q:{sh['quality']:.0%}, {sh['land_count']} lands, {sh['mulligans']} mulls):"
    )
    print(f"    {', '.join(sh['cards'])}")

print(f"\n{'='*60}")
print("ADVANCED GOLDFISH TEST PASSED!")
print(f"{'='*60}")
