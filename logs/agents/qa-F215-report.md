# QA Report — F215: GoldFish Phase 5 (Combat Keywords + Polish + Persistence + Advanced AI)

**Date:** 2026-12-27
**Agent:** QA
**Verdict:** PASSED (after fixes)

---

## 1. Backend Tests

**Command:**
```
pytest tests/unit/decks/test_keywords.py tests/unit/decks/test_keyword_combat.py
       tests/unit/decks/test_ai_intermediate.py tests/unit/decks/test_keyword_display.py
       tests/unit/database/test_game_results.py tests/unit/api/test_duel_history.py
```

**Result:** 138 passed (124 original + 14 QA gap-fill)

All F215 backend test files pass. No failures.

---

## 2. Frontend Tests

**Command:**
```
cd frontend && npx vitest run src/tests/components/KeywordBadges.test.tsx
  src/tests/components/AnimatedCard.test.tsx src/tests/components/PlayByPlayLog.test.tsx
  src/tests/pages/LeaderboardPage.test.tsx src/tests/pages/DuelPage.mobile.test.tsx
```

**Result:** 5 test files, 48 tests passed

Note: `DuelPage.mobile.test.tsx` emits React warnings about `layout` and `layoutId`
props from framer-motion being passed to DOM elements. These are cosmetic warnings,
not errors, and are a known framer-motion behavior with no functional impact.

---

## 3. Regression Tests

**Command:**
```
pytest tests/unit/decks/test_duel_engine.py tests/unit/decks/test_arena.py
```

**Result:** 53 passed. No regressions in existing duel engine or arena tests.

**Combined total (F215 + regression):** 191 passed, 0 failed.

---

## 4. Frontend Build

**Initial result:** FAILED

**Error:** `PlayByPlayLog.tsx` lines 32-33 — `Cannot find namespace 'JSX'`.
TypeScript strict mode does not expose the global `JSX` namespace in React 19.

**Fix applied:** Replaced `JSX.Element` with `ReactNode` from React, which is
the idiomatic type for renderable content in modern React.

**File:** `frontend/src/components/goldfish/PlayByPlayLog.tsx`

**After fix:** Build succeeds. 1389 modules transformed, 91 precache entries.

---

## 5. Backend Lint

**Initial result:** 2 errors

1. `src/decks/ai_player.py:844` — `F841` unused variable `b_toughness`
2. `src/decks/game_actions.py:7` — `I001` unsorted import block

**Fixes applied:**
- Removed unused `b_toughness` assignment in `ai_player.py`
- Reordered imports in `game_actions.py` (moved `parse_keywords` after `game_state`)

**After fix:** `All checks passed!`

---

## 6. Deliverable Verification

| Deliverable | Status | Path |
|---|---|---|
| F215-architecture.mmd | EXISTS, valid Mermaid | `docs/diagrams/F215-architecture.mmd` |
| F215-journey.mmd | EXISTS, valid Mermaid | `docs/diagrams/F215-journey.mmd` |
| PRD mentions Phase 5 | YES (FASE 5 section at line 498) | `docs/prd/goldfish-simulator.md` |
| README mentions Phase 5 | YES (line 62) | `README.md` |

All deliverables verified.

---

## 7. Test Gaps Filled

### 7a. Keyword parser edge cases (10 new tests)

**File:** `tests/unit/decks/test_keywords.py` — class `TestParseKeywordsQAGapFill`

| Test | Scenario |
|---|---|
| `test_whitespace_only_oracle_text` | Whitespace-only string returns empty set |
| `test_flash_keyword` | Flash keyword parsed correctly |
| `test_ward_keyword` | Ward keyword parsed before rules text |
| `test_protection_keyword` | Protection keyword parsed |
| `test_flash_flying_combo` | Multi-keyword with flash |
| `test_all_keywords_on_one_line` | 5 keywords on one line |
| `test_keyword_with_trailing_whitespace` | Trailing spaces don't break parser |
| `test_keyword_with_leading_whitespace` | Leading spaces don't break parser |
| `test_first_strike_before_rules_text` | Multi-word keyword before newline |
| `test_double_strike_before_period` | Multi-word keyword before period |

Also added `test_contains_utility_keywords` to verify flash/ward/defender/haste/protection
are in `COMBAT_KEYWORDS`.

### 7b. API error scenarios (3 new tests)

**File:** `tests/unit/api/test_duel_history.py` — class `TestAPIErrorScenarios`

| Test | Scenario |
|---|---|
| `test_concede_invalid_session_returns_404` | Invalid session ID returns 404 |
| `test_history_invalid_game_type_returns_all` | Unknown game_type filter returns empty |
| `test_deck_stats_nonexistent_deck` | Stats for non-existent deck returns zeroes |

---

## 8. Summary of Fixes Applied

| File | Issue | Fix |
|---|---|---|
| `frontend/src/components/goldfish/PlayByPlayLog.tsx` | `JSX` namespace not found (TS build error) | Replaced `JSX.Element` with `ReactNode` from React |
| `src/decks/ai_player.py` | Unused variable `b_toughness` (F841) | Removed unused assignment |
| `src/decks/game_actions.py` | Unsorted imports (I001) | Reordered `parse_keywords` import after `game_state` |

---

## 9. Final Verdict

**PASSED**

All 191 backend tests pass (including 14 new QA gap-fill tests). All 48 frontend
tests pass. Frontend builds successfully. Lint is clean. All deliverables exist
and are correct. Three issues were found and fixed during validation.
