"""Test AI player goldfish execution."""

import random

from src.decks.ai_player import AIPlayer
from src.decks.game_actions import initialize_game
from src.decks.game_state import GameState

cards = [
    {
        "name_en": "Lathliss, Dragon Queen",
        "quantity": 1,
        "mana_cost": "{4}{R}{R}",
        "type_line": "Legendary Creature - Dragon",
        "power": "6",
        "toughness": "6",
    },
    {
        "name_en": "Terror of the Peaks",
        "quantity": 1,
        "mana_cost": "{3}{R}{R}",
        "type_line": "Creature - Dragon",
        "power": "5",
        "toughness": "4",
    },
    {
        "name_en": "Goldspan Dragon",
        "quantity": 1,
        "mana_cost": "{3}{R}{R}",
        "type_line": "Creature - Dragon",
        "power": "4",
        "toughness": "4",
    },
    {
        "name_en": "Scourge of Valkas",
        "quantity": 1,
        "mana_cost": "{2}{R}{R}{R}",
        "type_line": "Creature - Dragon",
        "power": "4",
        "toughness": "4",
    },
    {
        "name_en": "Dragonspeaker Shaman",
        "quantity": 1,
        "mana_cost": "{1}{R}{R}",
        "type_line": "Creature - Human Barbarian",
        "power": "2",
        "toughness": "2",
    },
    {
        "name_en": "Sol Ring",
        "quantity": 1,
        "mana_cost": "{1}",
        "type_line": "Artifact",
    },
    {
        "name_en": "Arcane Signet",
        "quantity": 1,
        "mana_cost": "{2}",
        "type_line": "Artifact",
    },
    {
        "name_en": "Lightning Bolt",
        "quantity": 1,
        "mana_cost": "{R}",
        "type_line": "Instant",
    },
    {
        "name_en": "Chaos Warp",
        "quantity": 1,
        "mana_cost": "{2}{R}",
        "type_line": "Instant",
    },
    {
        "name_en": "Dragon Tempest",
        "quantity": 1,
        "mana_cost": "{1}{R}",
        "type_line": "Enchantment",
    },
    {
        "name_en": "Mountain",
        "quantity": 25,
        "type_line": "Basic Land - Mountain",
    },
    {"name_en": "Castle Embereth", "quantity": 1, "type_line": "Land"},
    {"name_en": "Cavern of Souls", "quantity": 1, "type_line": "Land"},
]

rng = random.Random(42)
state = GameState(deck_name="Lathliss Dragons")
initialize_game(state, cards, commander_name="Lathliss, Dragon Queen", rng=rng)
player = state.current_player

print("=" * 60)
print("AI GOLDFISH TEST: Lathliss Dragons")
print("=" * 60)

# Test mulligan evaluation
ai = AIPlayer(difficulty="basic")
quality = ai.evaluate_hand(player.hand)
should_mull, reason = ai.should_mulligan(player.hand, 0)
print(f"\nOpening hand: {[c.name for c in player.hand]}")
print(f"Quality: {quality:.0%}")
print(f"Mulligan? {should_mull} — {reason}")

# Run AI goldfish
print("\n--- AI GOLDFISH (10 turns) ---")
turn_plans = ai.run_goldfish(state, max_turns=10)

total_damage = 0
for tp in turn_plans:
    print(f"\n  Turn {tp.turn}:")
    for d in tp.decisions:
        icon = {
            "play_land": "  [LAND]",
            "cast": "  [CAST]",
            "attack": "  [ATK] ",
            "combat_damage": "  [DMG] ",
        }.get(d.action, "  [???] ")
        print(f"  {icon} {d.reasoning}")
        if d.action == "combat_damage":
            # Extract damage from reasoning
            import re

            m = re.search(r"Deal (\d+)", d.reasoning)
            if m:
                total_damage += int(m.group(1))

# Final state
print("\n--- FINAL STATE ---")
print(f"Turn: {state.turn}")
print(f"Life: {player.life}")
print(f"Library: {len(player.library)}")
print(f"Hand: {len(player.hand)} — {[c.name for c in player.hand]}")
bf = [c.name for c in player.battlefield if not c.is_land]
print(f"Battlefield: {bf}")
print(f"Lands: {sum(1 for c in player.battlefield if c.is_land)}")
print(f"Graveyard: {len(player.graveyard)}")
print(f"CMD: {[c.name for c in player.command_zone]}")
print(f"Total combat damage (goldfish): {total_damage}")
print(f"Actions logged: {len(state.action_log)}")

# Assertions
assert state.turn >= 10, f"Expected turn >= 10, got {state.turn}"
assert len(player.battlefield) > 0, "Should have permanents"
assert total_damage > 0, "Should have dealt damage"

print(f"\n{'=' * 60}")
print("AI PLAYER TEST PASSED!")
print(f"{'=' * 60}")
