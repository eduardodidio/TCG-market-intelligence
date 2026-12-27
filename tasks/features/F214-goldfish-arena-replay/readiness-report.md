# F214 Readiness Report — GoldFish Phase 4: Arena + Replay

**Auditor:** QA Agent
**Date:** 2026-12-27
**Scope:** 12 tasks (T01-T12), 5 Waves (0-4)

---

## 1. Task Structure Completeness

Every task must have: User Story, Dev Notes, Testing sections.

| Task | User Story | Dev Notes | Testing | Status |
|------|-----------|-----------|---------|--------|
| T01  | Yes       | Yes       | Yes     | PASS   |
| T02  | Yes       | Yes       | Yes     | PASS   |
| T03  | Yes       | Yes       | Yes     | PASS   |
| T04  | Yes       | Yes       | Yes     | PASS   |
| T05  | Yes       | Yes       | Yes     | PASS   |
| T06  | Yes       | Yes       | Yes     | PASS   |
| T07  | Yes       | Yes       | Yes     | PASS   |
| T08  | Yes       | Yes       | Yes     | PASS   |
| T09  | Yes       | Yes       | Yes     | PASS   |
| T10  | Yes       | Yes       | Yes     | PASS   |
| T11  | Yes       | Yes       | Yes     | PASS   |
| T12  | Yes       | Yes       | Yes     | PASS   |

**Result: PASS** -- All 12 tasks have the three required sections.

---

## 2. Wave File Conflict Analysis

No two tasks in the same Wave should touch the same files.

### Wave 0 (T01, T02) -- PASS
- T01: `src/decks/duel_engine.py` (new), modifies `src/decks/game_state.py`
- T02: modifies `src/decks/ai_player.py`
- No overlap.

### Wave 1 (T03, T04) -- FAIL
- T03: `src/api/routers/duel.py` (new), `src/api/schemas/duel.py` (new), modifies `src/api/app.py`
- T04: `frontend/src/pages/DuelPage.tsx` (new), `frontend/src/api/duel.ts` (new), modifies `frontend/src/App.tsx`
- No file overlap between T03 and T04 themselves.
- **However, T04 declares a dependency on T03** (see Section 3 below). If they are truly parallel in Wave 1, T04 cannot depend on T03. If T04 must wait for T03, they are not parallel.

### Wave 2 (T05, T06) -- PASS
- T05: modifies `frontend/src/components/goldfish/DeckSelector.tsx`, `DeckSlot.tsx` (new)
- T06: `src/decks/arena.py` (new), adds endpoint to `src/api/routers/duel.py`
- No overlap. (T06 adds to `duel.py` created by T03 in Wave 1 -- fine since Wave 1 is complete.)

### Wave 3 (T07, T08, T09) -- FAIL
- T07: modifies `src/decks/arena.py`, adds endpoint to `src/api/routers/duel.py`
- T08: `src/decks/replay.py` (new), adds endpoints to `src/api/routers/duel.py`
- T09: modifies `src/decks/arena.py`, adds endpoint to `src/api/routers/duel.py`
- **Conflicts:**
  1. `src/api/routers/duel.py` -- T07, T08, and T09 all add endpoints to this file.
  2. `src/decks/arena.py` -- T07 and T09 both modify this file.
- **Severity: MEDIUM.** These are additive changes (new functions, new endpoints) so merge conflicts are likely resolvable, but they violate the parallel-safety rule. Recommended fix: assign T09 to Wave 3b (after T07+T08), or merge T07+T09 into one task since both extend `arena.py`.

### Wave 4 (T10, T11, T12) -- FAIL
- T10: `ArenaPage.tsx` (new), `arena.ts` (new), modifies `frontend/src/App.tsx`
- T11: `ReplayPage.tsx` (new), modifies `frontend/src/api/duel.ts`, modifies `frontend/src/App.tsx`
- T12: test files only (no production file overlap)
- **Conflict:** T10 and T11 both modify `frontend/src/App.tsx` (adding routes).
- **Severity: LOW.** Both add route entries -- a simple additive merge. But it technically violates the rule.

**Result: FAIL** -- Waves 3 and 4 have file overlaps; Wave 1 has a dependency issue (see below).

---

## 3. Wave Dependency Correctness

### Dependency graph (from task headers):

```
T01 (W0) -- no deps
T02 (W0) -- no deps
T03 (W1) -- depends T01, T02
T04 (W1) -- depends T01, T02, T03   <-- PROBLEM
T05 (W2) -- depends T03, T04
T06 (W2) -- depends T01, T02, T03
T07 (W3) -- depends T06
T08 (W3) -- depends T01, T06
T09 (W3) -- depends T06, T08
T10 (W4) -- depends T05, T06, T07
T11 (W4) -- depends T04, T08, T09
T12 (W4) -- depends T01-T11
```

### Issues found:

**3a. T04 depends on T03, but both are Wave 1 (parallel) -- FAIL**

T04's header says `Depends on: T01, T02, T03`. Since T03 is in the same wave, T04 would need T03 to be completed first. This means T03 and T04 cannot truly run in parallel.

**Fix options:**
- Move T04 to Wave 2 (and shift Wave 2 tasks to Wave 3, etc.)
- Remove T03 from T04's dependencies if T04 can be developed against a mock/stubbed API. T04 creates the frontend client (`duel.ts`) with API function signatures that must match T03's endpoints, but can be coded independently and integrated at runtime. This is likely safe -- just remove T03 from T04's declared deps and note integration testing happens at Wave 2.

**3b. T09 depends on T08, but both are Wave 3 (parallel) -- FAIL**

T09's header says `Depends on: T06, T08`. T08 is in the same Wave 3. T09 needs `ReplayData` from T08's `replay.py` to generate summaries.

**Fix options:**
- Move T09 to Wave 3b (sequential after T08 within Wave 3).
- Or move T09 to Wave 4.

**3c. No circular dependencies -- PASS**

The dependency graph is a DAG. No cycles detected.

**3d. No missing dependencies -- PASS**

All declared deps reference valid task IDs within the feature.

**Result: FAIL** -- Two intra-wave dependency violations (T04->T03 in W1, T09->T08 in W3).

---

## 4. Referenced Existing Files

All files referenced as "existing" in the tasks must exist in the codebase.

| Referenced File | Exists |
|----------------|--------|
| `src/decks/game_state.py` | Yes |
| `src/decks/game_actions.py` | Yes |
| `src/decks/ai_player.py` | Yes |
| `src/decks/session_manager.py` | Yes |
| `src/api/routers/goldfish_interactive.py` | Yes |
| `src/api/app.py` | Yes |
| `src/api/schemas/goldfish_interactive.py` (GoldfishActionRequest, CardInstanceSchema, etc.) | Yes |
| `frontend/src/pages/GoldFishPage.tsx` | Yes |
| `frontend/src/pages/SimStatsPage.tsx` | Yes |
| `frontend/src/components/goldfish/DeckSelector.tsx` | Yes |
| `frontend/src/components/goldfish/CardToken.tsx` | Yes |
| `frontend/src/components/goldfish/PlaymatZone.tsx` | Yes |
| `frontend/src/components/goldfish/ActionLog.tsx` | Yes |
| `frontend/src/App.tsx` | Yes |

### Key symbols verified in existing files:

| Symbol | File | Exists |
|--------|------|--------|
| `GameState.active_player` | `game_state.py` | Yes |
| `GameState.game_over` | `game_state.py` | Yes |
| `GameState.winner` | `game_state.py` | Yes |
| `GameState.action_log` | `game_state.py` | Yes |
| `GameState.snapshot()` | `game_state.py` | Yes |
| `GameState.restore_snapshot()` | `game_state.py` | Yes |
| `AIPlayer` class | `ai_player.py` | Yes |
| `AIPlayer.plan_turn()` | `ai_player.py` | Yes |
| `AIPlayer.execute_goldfish_turn()` | `ai_player.py` | Yes |
| `AIDecision` dataclass | `ai_player.py` | Yes |
| `GoldfishActionRequest` | `schemas/goldfish_interactive.py` | Yes |
| `CardInstanceSchema` | `schemas/goldfish_interactive.py` | Yes |
| `ActionRecordSchema` | `schemas/goldfish_interactive.py` | Yes |
| `AIDecisionSchema` | `schemas/goldfish_interactive.py` | Yes |
| `SessionManager` | `session_manager.py` | Yes |

**Result: PASS** -- All referenced existing files and symbols are confirmed present.

---

## 5. New Module/Function Declarations

All files marked as "new" must not already exist (no silent overwrites).

| New File | Currently Exists | Status |
|----------|-----------------|--------|
| `src/decks/duel_engine.py` | No | PASS |
| `src/decks/arena.py` | No | PASS |
| `src/decks/replay.py` | No | PASS |
| `src/api/routers/duel.py` | No | PASS |
| `src/api/schemas/duel.py` | No | PASS |
| `frontend/src/pages/DuelPage.tsx` | No | PASS |
| `frontend/src/pages/ArenaPage.tsx` | No | PASS |
| `frontend/src/pages/ReplayPage.tsx` | No | PASS |
| `frontend/src/api/duel.ts` | No | PASS |
| `frontend/src/api/arena.ts` | No | PASS |
| `frontend/src/components/goldfish/DeckSlot.tsx` | No | PASS |
| Various new sub-components (OpponentBoard, CombatZone, etc.) | No | PASS |

No task references a function from a new module without that module being declared as "new" in an earlier or same-wave task.

**Result: PASS**

---

## Summary

| Check | Result |
|-------|--------|
| 1. Task structure (User Story / Dev Notes / Testing) | PASS |
| 2. No same-wave file conflicts | FAIL |
| 3. Wave dependencies correct | FAIL |
| 4. Referenced existing files exist | PASS |
| 5. New modules properly declared | PASS |

---

## Verdict: BLOCKED

### Blocking issues (must fix before development starts):

1. **T04 depends on T03 but both are Wave 1.** T04 explicitly lists T03 as a dependency. Either remove T03 from T04's deps (frontend can be coded against API stubs) or move T04 to a separate wave after T03.

2. **T09 depends on T08 but both are Wave 3.** T09's `generate_summary()` takes `ReplayData` from T08's `replay.py`. T09 cannot be developed in parallel with T08. Move T09 to Wave 3b or Wave 4.

3. **Wave 3: T07, T08, T09 all modify `src/api/routers/duel.py` and T07+T09 both modify `src/decks/arena.py`.** Even if T09 is moved out, T07 and T08 still both add endpoints to `duel.py`. This is a low-risk additive conflict but should be acknowledged.

### Recommended fixes:

- **Option A (minimal):** Remove T03 from T04's dep list (note: integration tested at Wave 2). Move T09 from Wave 3 to Wave 4 (runs with T10, T11, T12). Accept T07+T08 both touching `duel.py` as a low-risk additive merge.

- **Option B (clean):** Restructure into 6 waves:
  - W0: T01, T02
  - W1: T03
  - W2: T04, T05, T06 (all depend on W0-W1, no file overlap)
  - W3: T07, T08
  - W4: T09 (depends on T08)
  - W5: T10, T11, T12

Once blocking issues 1 and 2 are resolved, the feature plan is ready for development.
