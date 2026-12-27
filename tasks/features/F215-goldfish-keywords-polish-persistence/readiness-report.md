# Readiness Report — F215

**Date:** 2026-12-27
**Verdict:** BLOCKED

## Issues Found

### 1. BLOCKED — Wave 3 file conflict: T06 and T08 both modify `DuelPage.tsx`

- **T06** (Framer-motion card animations) wraps battlefield cards in `<AnimatePresence>`, adds tap/attack variants, and flashes damage on life totals — all inside `DuelPage.tsx`.
- **T08** (Keyword ability indicators) adds `<KeywordBadges keywords={card.keywords} />` to battlefield card rendering inside `DuelPage.tsx`.

Both tasks modify the same battlefield card rendering section of `DuelPage.tsx`. Running them in parallel (same wave) will cause merge conflicts.

### 2. INFO — No other conflicts detected

All other waves are clean:

| Wave | Tasks | Files | Conflict? |
|------|-------|-------|-----------|
| 0 | T01 + T02 | game_state/game_actions/keywords.py vs models/repository.py | None |
| 1 | T03 | duel_engine.py (solo) | N/A |
| 2 | T04 + T05 | ai_player.py vs duel.py router + schemas/duel.py | None |
| 3 | T06 + T07 + T08 | **DuelPage.tsx touched by T06 AND T08** | **CONFLICT** |
| 4 | T09 + T10 | DuelPage/ArenaPage/ReplayPage vs arena.py/duel_engine.py/ReplayDecisionPanel/PlayByPlayLog | None |
| 5 | T11 + T12 | test files vs doc files | None |

### 3. INFO — Cross-wave dependencies are correct

- T03 (Wave 1) depends on T01 (Wave 0) — valid
- T04 (Wave 2) depends on T01 (Wave 0) and T03 (Wave 1) — valid
- T05 (Wave 2) depends on T02 (Wave 0) — valid
- T07 (Wave 3) notes dependency on T05 (Wave 2) API — valid (earlier wave)
- T09 (Wave 4) depends on T06 and T08 (Wave 3) — valid
- T10 (Wave 4) depends on T01 (Wave 0) and T03 (Wave 1) — valid
- T11, T12 (Wave 5) depend on all prior waves — valid

No reverse dependencies (later wave depended on by earlier wave) were found.

## Resolution

Move **T08** from Wave 3 to Wave 2 (runs in parallel with T04 and T05 — no file overlap), or move T08 to a new Wave 3.5 after T06 completes:

**Option A — Move T08 to Wave 2** (preferred, fewer waves):
- Wave 2 becomes: T04 (ai_player.py) + T05 (duel.py router + schemas) + T08 (KeywordBadges.tsx + DuelPage.tsx + OpponentBoard.tsx)
- No file conflicts in Wave 2 (all backend vs frontend, plus T08 is frontend-only)
- T08 has no backend dependency — it only needs `keywords` in the card schema, which T01 (Wave 0) provides
- Wave 3 becomes: T06 (DuelPage.tsx animations) + T07 (LeaderboardPage.tsx) — no conflict

**Option B — Split Wave 3 into 3a and 3b:**
- Wave 3a: T06 (animations on DuelPage.tsx) + T07 (LeaderboardPage.tsx)
- Wave 3b: T08 (keyword badges on DuelPage.tsx)
- Adds one extra sequential wave but is safer if there's concern about T08 needing T06's animated markup
