# F217 -- GoldFish Phase 7: Stack + Priority, Mana System, Enchantments & Artifacts

**Status:** planned
**Created:** 2026-12-28
**Feature ID:** F217

## Description

Phase 7 extends the GoldFish simulator with three major subsystems:

1. **Stack + Priority System** -- LIFO stack with priority passing, instant-speed
   responses, counterspells. Mana abilities bypass the stack.
2. **Colored Mana System** -- Lands produce specific colors (Plains=W, Island=U,
   Swamp=B, Mountain=R, Forest=G). Dual/tri lands produce multiple colors. Casting
   cost validation against available colored mana. Mana pool empties each phase.
3. **Enchantments & Artifacts** -- Non-creature permanents: Auras (attach to target),
   Equipment (attach/re-attach), global enchantments (continuous effects), artifact
   creatures (dual type).

## Wave Manifest

### Wave 0: Foundation -- new pure modules, no existing file edits
| Task | Title | Files Created | Status |
|------|-------|---------------|--------|
| T01 | Mana system module | `src/decks/mana_system.py` | planned |
| T02 | Stack + priority module | `src/decks/stack.py` | planned |
| T03 | Permanent types module (enchantments, artifacts, equipment) | `src/decks/permanent_types.py` | planned |

### Wave 1: Integration -- wire modules into existing game pipeline
| Task | Title | Files Modified | Status |
|------|-------|----------------|--------|
| T04 | CardInstance mana/permanent enrichment + build_deck wiring | `game_state.py`, `game_actions.py` | planned |
| T05 | Mana production on land play + tap-for-mana action | `game_actions.py` | planned |
| T06 | Cast cost validation using colored mana | `game_actions.py` | planned |

### Wave 2: Stack + duel engine integration
| Task | Title | Files Modified | Status |
|------|-------|----------------|--------|
| T07 | Stack integration into duel_engine.py (spell resolution, instants) | `duel_engine.py` | planned |
| T08 | Enchantment + artifact battlefield handling in duel_engine.py | `duel_engine.py` (helpers only) | planned |

### Wave 3: AI awareness + API updates
| Task | Title | Files Modified/Created | Status |
|------|-------|------------------------|--------|
| T09 | AI mana-aware casting + instant-speed decisions | `ai_player.py` | planned |
| T10 | API endpoint updates (mana display, stack state, permanent info) | `src/api/routers/duel.py`, `src/api/schemas/duel.py` | planned |

### Wave 4: Frontend UI
| Task | Title | Files Modified/Created | Status |
|------|-------|------------------------|--------|
| T11 | Mana pool display + land color indicators | `frontend/src/components/goldfish/ManaPoolDisplay.tsx`, `frontend/src/pages/DuelPage.tsx` | planned |
| T12 | Stack visualization + enchantment/equipment cards UI | `frontend/src/components/goldfish/StackDisplay.tsx`, `frontend/src/components/goldfish/PermanentCard.tsx` | planned |

### Wave 5: Tests + docs
| Task | Title | Files Created | Status |
|------|-------|---------------|--------|
| T13 | Backend test coverage (mana, stack, permanents) | `tests/decks/test_mana_system.py`, `tests/decks/test_stack.py`, `tests/decks/test_permanent_types.py` | planned |
| T14 | Integration tests (duel_engine with stack + mana + permanents) | `tests/decks/test_duel_mana_stack.py` | planned |
| T15 | Frontend tests + docs/diagrams + README update | `frontend/src/components/goldfish/__tests__/ManaPoolDisplay.test.tsx`, `frontend/src/components/goldfish/__tests__/StackDisplay.test.tsx`, `docs/diagrams/F217-architecture.mmd`, `docs/diagrams/F217-journey.mmd` | planned |

## Dependencies

- F215 (Phase 5) -- keywords.py, duel_engine.py with keyword combat, game_state.py with CardInstance
- F216 (Phase 6) -- triggers.py, static_abilities.py, ai_player.py with expert difficulty
- PlayerState.mana_pool already exists in game_state.py (dict with W/U/B/R/G/C keys)

## Key Decisions

1. **Stack is a new module** (`stack.py`) -- pure data structure, no game state mutation.
   The duel_engine calls stack methods and applies results.
2. **Mana system is pure** -- `mana_system.py` parses mana costs, validates payment,
   determines land color production. No DB, no API imports.
3. **Permanent types** -- `permanent_types.py` classifies cards (aura, equipment, global
   enchantment, artifact creature) from type_line. Provides attach/detach logic.
4. **Mana abilities don't use the stack** -- tapping a land for mana is a special action
   that resolves immediately (MTG rules 605.1).
5. **Mana pool empties each phase** -- simplified from MTG rules (which empty each step).
   This avoids complexity while still requiring mana management.
6. **No new DB tables** -- all state lives in-memory within GameState/DuelState.
7. **Backward compatible** -- existing games without mana validation still work.
   The mana system is opt-in via a flag on DuelState.

## Risks

- Mana cost parsing must handle hybrid mana `{W/U}`, Phyrexian `{W/P}`, and X costs
- Stack priority passing in AI context must stay fast (< 50ms per decision)
- Equipment re-attach cost parsing is complex; we support basic equip costs only
- Aura "enchant creature" targeting is simplified (no shroud/hexproof checks in Phase 7)
