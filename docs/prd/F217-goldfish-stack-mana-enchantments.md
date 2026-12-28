# F217 — GoldFish Phase 7: Stack + Priority, Mana System, Enchantments & Artifacts

## Problem
The goldfish/duel simulator lacks realistic mana management, spell timing (stack), and non-creature permanent handling. Players can cast any spell without paying colored mana, there's no way to respond to spells, and enchantments/equipment have no mechanical effect.

## Solution
Three new pure Python modules plus integration into existing game pipeline:
1. **mana_system.py** — Mana cost parsing, colored mana pools, land production, auto-tap algorithm
2. **stack.py** — LIFO spell stack, priority passing, instant-speed validation
3. **permanent_types.py** — Card classification (aura/equipment/global), attach/detach logic, buff parsing

## Goals
- Colored mana requirements for casting spells
- Lands produce specific colors; mana pool empties each turn
- Spells use the stack; opponents can respond with instants/counterspells
- Equipment and auras attach to creatures with stat bonuses
- AI understands mana colors and can hold mana for instant responses
- Full backward compatibility — existing games unaffected

## Non-Goals
- Planeswalker loyalty abilities
- Full MTG rules engine (only common patterns supported)
- Life payment for Phyrexian mana
- Mana abilities from non-land permanents

## New Modules
| Module | Purpose |
|--------|---------|
| `mana_system.py` | ManaCost parser, ManaPool, land_produces, auto_tap_lands |
| `stack.py` | GameStack LIFO, StackItem, priority, is_instant_speed |
| `permanent_types.py` | PermanentInfo, classify_permanent, can_attach_to |

## New API Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/duel/{id}/tap-mana` | POST | Tap land for mana (immediate) |
| `/duel/{id}/respond` | POST | Cast instant in response |
| `/duel/{id}/pass-priority` | POST | Pass priority (resolves if all pass) |
| `/duel/{id}/attach` | POST | Attach equipment/aura |

## New Frontend Components
- `ManaPoolDisplay` — Colored mana circles with counts
- `StackDisplay` — LIFO stack visualization with priority
- `PermanentCard` — Type-specific borders for enchantments/equipment
- `LandColorBadge` — Color production dots on lands

## Success Metrics
- All ~75 new backend tests pass
- All ~18 new frontend tests pass
- Backward compat: existing duel/goldfish tests unaffected
- Stack resolution < 10ms per item
- AI mana decisions < 50ms per turn
