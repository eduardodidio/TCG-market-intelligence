# F216 — GoldFish Phase 6: Triggered Abilities + Static Abilities + Multiplayer + Expert AI + Matchup Analytics

**Status:** planned
**Created:** 2026-12-27
**Feature ID:** F216

## Description

Phase 6 of the GoldFish simulator adds:
1. Triggered ability engine (ETB, dies, attack, damage triggers)
2. Static abilities (lord/anthem +X/+Y effects)
3. Expert AI difficulty (trigger-aware, threat assessment with buffs)
4. Multiplayer FFA (3-4 players, turn rotation, target selection)
5. Matchup analytics (win matrix, meta positioning from game_results)

## Wave Manifest

### Wave 0: Foundation — new modules, no existing file edits
| Task | Title | Files Created | Status |
|------|-------|---------------|--------|
| T01 | Trigger parser module | `src/decks/triggers.py` | planned |
| T02 | Static ability parser module | `src/decks/static_abilities.py` | planned |
| T03 | Matchup analyzer module | `src/decks/matchup_analyzer.py` | planned |

### Wave 1: Integration — wire parsers into existing game pipeline
| Task | Title | Files Modified | Status |
|------|-------|----------------|--------|
| T04 | CardInstance enrichment + build_deck wiring | `game_state.py`, `game_actions.py` | planned |
| T05 | Trigger resolution in duel_engine combat | `duel_engine.py` | planned |
| T06 | Static ability board-state modifiers | `duel_engine.py` (helpers only) | planned |

### Wave 2: Expert AI + Multiplayer engine (parallel — different files)
| Task | Title | Files Modified/Created | Status |
|------|-------|------------------------|--------|
| T07 | Expert AI difficulty in ai_player.py | `ai_player.py` | planned |
| T08 | Multiplayer duel engine | `src/decks/multiplayer_engine.py` | planned |

### Wave 3: API + Frontend schemas (parallel — different files)
| Task | Title | Files Modified/Created | Status |
|------|-------|------------------------|--------|
| T09 | Multiplayer + matchup API endpoints | `src/api/routers/duel.py`, `src/api/schemas/duel.py` | planned |
| T10 | MatchupMatrixPage frontend | `frontend/src/pages/MatchupMatrixPage.tsx`, `frontend/src/api/duel.ts` | planned |

### Wave 4: Frontend multiplayer + arena integration (parallel)
| Task | Title | Files Modified/Created | Status |
|------|-------|------------------------|--------|
| T11 | Multiplayer lobby + game UI | `frontend/src/pages/MultiplayerPage.tsx`, `frontend/src/api/multiplayer.ts` | planned |
| T12 | Arena multiplayer bracket + play-by-play triggers | `src/decks/arena.py`, `src/decks/tournament.py` | planned |

### Wave 5: Tests + docs
| Task | Title | Files Created | Status |
|------|-------|---------------|--------|
| T13 | Backend test coverage (triggers, static, multiplayer, expert AI, matchup) | `tests/decks/test_triggers.py`, `tests/decks/test_static_abilities.py`, `tests/decks/test_multiplayer_engine.py`, `tests/decks/test_matchup_analyzer.py`, `tests/decks/test_expert_ai.py` | planned |
| T14 | Frontend test coverage + docs update | `frontend/src/pages/__tests__/MatchupMatrixPage.test.tsx`, `frontend/src/pages/__tests__/MultiplayerPage.test.tsx`, `docs/diagrams/F216-architecture.mmd`, `docs/diagrams/F216-journey.mmd`, `README.md` | planned |

## Dependencies

- F215 (Phase 5) — keywords.py, duel_engine.py with keyword combat, ai_player.py with intermediate difficulty, game_state.py with CardInstance.keywords, arena.py, tournament.py
- CardRow.oracle_text in DB (exists since F103 catalog)
- GameResultRow (exists since F215) — used by matchup analyzer

## Risks

- Trigger parsing is heuristic — oracle text is complex, we handle common patterns only
- Static abilities only cover +X/+Y anthems, not arbitrary continuous effects
- Multiplayer combat: attacker picks one defending player per attack step
- Expert AI must stay fast (< 100ms per turn decision)
- Matchup analytics are read-only queries on game_results — no new DB tables
