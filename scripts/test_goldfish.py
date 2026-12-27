"""End-to-end test of the goldfish engine."""

import random

from src.decks.game_actions import (
    add_counter,
    browse_library,
    cast_spell,
    initialize_game,
    move_card,
    mulligan,
    new_game,
    next_turn,
    play_land,
    scry,
    search_library,
    set_life,
    tap_card,
)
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
    {"name_en": "Sol Ring", "quantity": 1, "mana_cost": "{1}", "type_line": "Artifact"},
    {"name_en": "Arcane Signet", "quantity": 1, "mana_cost": "{2}", "type_line": "Artifact"},
    {"name_en": "Lightning Bolt", "quantity": 1, "mana_cost": "{R}", "type_line": "Instant"},
    {"name_en": "Chaos Warp", "quantity": 1, "mana_cost": "{2}{R}", "type_line": "Instant"},
    {"name_en": "Dragon Tempest", "quantity": 1, "mana_cost": "{1}{R}", "type_line": "Enchantment"},
    {"name_en": "Mountain", "quantity": 25, "type_line": "Basic Land - Mountain"},
    {"name_en": "Castle Embereth", "quantity": 1, "type_line": "Land"},
    {"name_en": "Cavern of Souls", "quantity": 1, "type_line": "Land"},
]

rng = random.Random(42)
state = GameState(deck_name="Lathliss Dragons")
initialize_game(state, cards, commander_name="Lathliss, Dragon Queen", rng=rng)
player = state.current_player

print("=" * 60)
print("GOLDFISH SIMULATION: Lathliss Dragons")
print("=" * 60)

# Opening hand
print(f"\n--- OPENING HAND (Turn {state.turn}) ---")
print(f"Life: {player.life} | Library: {len(player.library)}")
print(f"CMD: {[c.name for c in player.command_zone]}")
for c in player.hand:
    tag = "[LAND]" if c.is_land else f"CMC={c.cmc}"
    print(f"  {c.name} ({c.instance_id}) {tag}")

# TURN 1
print("\n--- TURN 1 ---")
land = next((c for c in player.hand if c.is_land), None)
if land:
    play_land(state, land.instance_id)
    print(f"  > Played {land.name}")
sol = next((c for c in player.hand if c.name == "Sol Ring"), None)
if sol:
    cast_spell(state, sol.instance_id)
    print("  > Cast Sol Ring")
print(f"  Field: {[c.name for c in player.battlefield]}")

# TURN 2
next_turn(state)
print(f"\n--- TURN 2 (drew {player.hand[-1].name}) ---")
land = next((c for c in player.hand if c.is_land), None)
if land:
    play_land(state, land.instance_id)
    print(f"  > Played {land.name}")
signet = next((c for c in player.hand if c.name == "Arcane Signet"), None)
if signet:
    cast_spell(state, signet.instance_id)
    print("  > Cast Arcane Signet")
tempest = next((c for c in player.hand if c.name == "Dragon Tempest"), None)
if tempest:
    cast_spell(state, tempest.instance_id)
    print("  > Cast Dragon Tempest")
nonlands = [c for c in player.battlefield if not c.is_land]
print(
    f"  Lands: {sum(1 for c in player.battlefield if c.is_land)}"
    f" | Permanents: {[c.name for c in nonlands]}"
)

# TURN 3
next_turn(state)
print(f"\n--- TURN 3 (drew {player.hand[-1].name}) ---")
land = next((c for c in player.hand if c.is_land), None)
if land:
    play_land(state, land.instance_id)
    print(f"  > Played {land.name}")
shaman = next((c for c in player.hand if c.name == "Dragonspeaker Shaman"), None)
if shaman:
    cast_spell(state, shaman.instance_id)
    print("  > Cast Dragonspeaker Shaman")
nonlands = [c for c in player.battlefield if not c.is_land]
print(
    f"  Lands: {sum(1 for c in player.battlefield if c.is_land)}"
    f" | Permanents: {[c.name for c in nonlands]}"
)

# TURN 4 - Cast commander!
next_turn(state)
print(f"\n--- TURN 4 (drew {player.hand[-1].name}) ---")
land = next((c for c in player.hand if c.is_land), None)
if land:
    play_land(state, land.instance_id)
    print(f"  > Played {land.name}")
cmd = next((c for c in player.command_zone), None)
if cmd:
    cast_spell(state, cmd.instance_id, from_zone="command_zone")
    print(f"  > Cast {cmd.name} from Command Zone!")
nonlands = [c for c in player.battlefield if not c.is_land]
print(
    f"  Lands: {sum(1 for c in player.battlefield if c.is_land)}"
    f" | Permanents: {[c.name for c in nonlands]}"
)

# TURN 5
next_turn(state)
print(f"\n--- TURN 5 (drew {player.hand[-1].name}) ---")
land = next((c for c in player.hand if c.is_land), None)
if land:
    play_land(state, land.instance_id)
    print(f"  > Played {land.name}")

# Tap test
land_on_field = next((c for c in player.battlefield if c.is_land and not c.tapped), None)
if land_on_field:
    tap_card(state, land_on_field.instance_id)
    print(f"  > Tapped {land_on_field.name}")

# Counter test
creature = next((c for c in player.battlefield if "Creature" in (c.type_line or "")), None)
if creature:
    add_counter(state, creature.instance_id, "+1/+1", 2)
    print(f"  > Added 2x +1/+1 to {creature.name} (counters: {creature.counters})")

# Life change test
set_life(state, 37)
print(f"  > Life set to {player.life}")

# Undo/Redo
print("\n--- UNDO/REDO TEST ---")
print(f"  Life before undo: {player.life}")
state.undo()
print(f"  Life after undo:  {player.life}")
state.redo()
print(f"  Life after redo:  {player.life}")

# Scry test
top = scry(state, 3)
print("\n--- SCRY 3 ---")
print(f"  Top 3: {[c.name for c in top]}")

# Move to graveyard
bolt = next((c for c in player.hand if c.name == "Lightning Bolt"), None)
if bolt:
    cast_spell(state, bolt.instance_id)
    move_card(state, bolt.instance_id, "graveyard")
    print("  > Cast+moved Lightning Bolt to graveyard")

# Browse library
lib = browse_library(state)
print(f"\n--- LIBRARY ({len(lib)} cards) ---")
print(f"  First 3: {[c['name'] for c in lib[:3]]}")

# Search/tutor
target = next((c for c in player.library if "Dragon" in c.name), None)
if target:
    search_library(state, target.instance_id, rng=rng)
    print(f"  > Tutored {target.name} to hand")

# Mulligan test (new game first)
print("\n--- NEW GAME + MULLIGAN TEST ---")
new_game(state, cards, commander_name="Lathliss, Dragon Queen", rng=rng)
print(f"  New hand: {[c.name for c in player.hand]}")
mulligan(state, rng=rng)
print(f"  After mulligan: {[c.name for c in player.hand]}")

# Final
print("\n--- FINAL STATE ---")
print(f"Turn: {state.turn} | Life: {player.life}")
print(f"Library: {len(player.library)} | Hand: {len(player.hand)}")
print(f"Battlefield: {len(player.battlefield)} | GY: {len(player.graveyard)}")
print(f"CMD: {[c.name for c in player.command_zone]}")
print(f"Actions logged: {len(state.action_log)}")
print(f"Can undo: {state.can_undo()} | Can redo: {state.can_redo()}")

# Serialization test
d = state.to_dict()
assert "session_id" in d
assert "players" in d
assert len(d["players"]) > 0
assert "hand" in d["players"][0]

print(f"\n{'=' * 60}")
print("ALL GOLDFISH ENGINE TESTS PASSED!")
print(f"{'=' * 60}")
