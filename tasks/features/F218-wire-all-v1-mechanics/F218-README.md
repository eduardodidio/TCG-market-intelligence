# F218 — Wire All V1 Mechanics

**Status:** planned
**Created:** 2026-12-28
**Feature ID:** F218
**Depends on:** F215 (keywords), F216 (triggers, static abilities), F217 (stack, mana, equipment/aura)

## Description

Complete the GoldFish simulator V1 by wiring all mechanics that were built
in F215-F217 but not yet activated during gameplay. This feature is
purely `src/decks/` changes -- no DB, no API, no frontend changes.

Key areas:
1. Fix broken ETB trigger event name (`"enters_the_battlefield"` vs `"etb"`)
2. Add `entered_turn` / `is_token` fields to CardInstance
3. State-based action checks (toughness <= 0 creatures die)
4. Trigger loop guard (max 100 depth)
5. Wire upkeep triggers in `advance_turn`
6. Token creation from CREATE_TOKEN trigger effect
7. +1/+1 counters in combat P/T calculations
8. Combat fixes: trample overflow, defender keyword, summoning sickness
9. Hexproof targeting validation
10. Equipment/aura AI awareness
11. AI respects summoning sickness, defender, uses triggers

## Wave Manifest

### Wave 0: Foundation -- CardInstance fields + trigger bugfix (no duel_engine edits)
| Task | Title | Primary File | Status |
|------|-------|-------------|--------|
| T01 | CardInstance new fields (entered_turn, is_token) + to_dict/restore | `game_state.py` | planned |
| T02 | Fix _fire_triggers event name mapping + loop guard | `triggers.py` | planned |

### Wave 1: State-based actions + upkeep triggers in duel_engine
| Task | Title | Primary File | Status |
|------|-------|-------------|--------|
| T03 | State-based actions checker + upkeep trigger hook in advance_turn | `duel_engine.py` | planned |

### Wave 2: Token creation + counter system in duel_engine
| Task | Title | Primary File | Status |
|------|-------|-------------|--------|
| T04 | Token creation + counter-aware P/T in _get_power/_get_toughness | `duel_engine.py` | planned |

### Wave 3: Combat fixes in duel_engine
| Task | Title | Primary File | Status |
|------|-------|-------------|--------|
| T05 | Defender + summoning sickness + trample overflow in combat | `duel_engine.py` | planned |

### Wave 4: Hexproof targeting validation in duel_engine
| Task | Title | Primary File | Status |
|------|-------|-------------|--------|
| T06 | Hexproof targeting validation for removal + aura | `duel_engine.py` | planned |

### Wave 5: AI awareness (different file from duel_engine)
| Task | Title | Primary File | Status |
|------|-------|-------------|--------|
| T07 | AI respects summoning sickness, defender, equips, triggers | `ai_player.py` | planned |

### Wave 6: Integration tests + docs
| Task | Title | Primary File | Status |
|------|-------|-------------|--------|
| T08 | Integration tests for all wired mechanics | `tests/decks/test_duel_mechanics.py` | planned |
| T09 | Docs: diagrams + PRD + README update | `docs/` | planned |

### Wave 7: Global win conditions + mana phase drain
| Task | Title | Primary File | Status |
|------|-------|-------------|--------|
| T10 | Poison (>=10 loses), decked out, infect/toxic keywords | `duel_engine.py` + `keywords.py` | planned |
| T11 | Mana pool empties on phase transition (not just turn) | `duel_engine.py` | planned |

### Wave 8: Frontend phase indicator + alternate win conditions
| Task | Title | Primary File | Status |
|------|-------|-------------|--------|
| T12 | Phase transition visual indicator (frontend) | `PhaseIndicator.tsx` + `DuelPage.tsx` | planned |
| T13 | "Win/Lose the game" card effects (Angel of Destiny, etc.) | `triggers.py` + `duel_engine.py` | planned |

## Constraints

- All changes in `src/decks/` (pure Python, no DB, no API)
- Backward compatible: `enable_stack=False` / `enable_mana=False` defaults preserved
- Only duel_engine.py is a serialization bottleneck -- max 1 task per Wave edits it
- Target: ~90 new tests across T01-T08

## Risks

- Trigger loop guard must handle cascading triggers (token ETB fires more triggers)
- State-based actions checked after every trigger resolution could slow games -- keep it lightweight
- Summoning sickness requires tracking `entered_turn` -- must be set at every ETB point (cast, token, resolve_top_of_stack)
