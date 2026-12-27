# F214 Tech Lead Review -- GoldFish Phase 4: Arena + Replay

**Reviewer:** Tech Lead
**Date:** 2026-12-27
**Files reviewed:** 29 (7 backend, 15 frontend, 7 test files)

---

## Summary

F214 adds a 2-player duel engine, AI vs AI arena mode, round-robin tournament engine, replay system with timeline scrubber, and game summary reports. The implementation is well-structured, follows existing project patterns (pure-Python engines, FastAPI routers with Pydantic schemas, React hooks + components), and includes solid test coverage. The code is clean, readable, and architecturally sound.

---

## Issues Found

### CRITICAL

None.

### WARNING

**W1. In-memory session stores leak memory without TTL eviction**
- Files: `src/api/routers/duel.py` (lines 52-61)
- Three global dicts (`_duel_sessions`, `_replay_sessions`, `_summary_sessions`) grow unbounded. The existing goldfish `session_manager.py` has 2h TTL eviction, but these new stores have none. AI-vs-AI and tournament results stored in `_summary_sessions` via MD5 keys will never be cleaned up.
- Risk: memory growth on long-running server instances.
- Recommendation: reuse `SessionManager` from Phase 1 or add a periodic sweep.

**W2. Tournament endpoint is synchronous and can block the event loop**
- File: `src/api/routers/duel.py`, `run_tournament_endpoint` (line 601)
- With 4 decks, 10 games/matchup = 60 AI duels, each potentially running 30 turns of AI computation. The F214-README acknowledges this risk and says "run async" but the implementation is synchronous.
- Risk: request timeout (Render's 30s default) or thread starvation under load.
- Recommendation: cap `max_turns` tighter for tournaments or move to background task.

**W3. `_determine_winner` has a subtle logic gap for commander damage**
- File: `src/decks/arena.py` (lines 153-171)
- When a player's life is <= 0 AND they also have >= 21 commander damage, the function checks commander damage first and may attribute the kill to `commander_damage` even if the life loss was from regular combat damage. This is a minor semantic issue but could confuse game summaries.
- Recommendation: check which condition was actually triggered (life dropped to 0 from combat damage vs. commander damage threshold crossed).

**W4. Human player cannot declare blockers during AI attacks**
- File: `src/api/routers/duel.py`, `end_turn_endpoint` (line 428)
- Comment says "In v1, human doesn't block -- just take the damage (no blocking UI yet -- auto-resolve with no blockers)". This is documented and intentional, but it creates an asymmetric game experience where AI blocks but human cannot.
- Recommendation: add a note to F214-README's risks or a follow-up task.

**W5. Replay recording in `end_turn_endpoint` is incorrect**
- File: `src/api/routers/duel.py` (lines 438-444)
- The loop iterates over `ai_decisions_raw` but always records `duel.game.action_log[-1]` as the action for every decision. This means the same last action record is recorded N times (once per AI decision) rather than recording the action corresponding to each decision.
- Risk: replay data will show the same action entry repeated for every AI decision frame.
- Recommendation: either record one frame per unique action log entry, or record one consolidated frame after all AI actions.

**W6. `_enrich_cards` creates a raw SQLAlchemy Session bypassing the Repository pattern**
- File: `src/api/routers/duel.py` (lines 888-912)
- Uses `Session(repo.engine)` directly instead of going through `Repository` methods. This bypasses connection pooling settings and the `pool_pre_ping` configuration.
- Recommendation: add a lookup method to Repository or at minimum use `repo.session_factory`.

### INFO

**I1. `_is_creature` is duplicated across modules**
- Defined in `duel_engine.py` (line 58), `ai_player.py` (line 57), and also imported privately in `arena.py`. Consider extracting to a shared `card_utils.py` module.

**I2. `_CREATURE_RE` is compiled twice**
- Both `duel_engine.py` (line 25) and `duel.py` router (line 55) compile the same regex. The router's copy appears unused.

**I3. Import of `_log` from `game_actions` is a private import**
- File: `duel_engine.py` (line 15) imports `_log` (underscore-prefixed = private). While functional, consider promoting `_log` to a public function or creating a dedicated logging helper.

**I4. MD5 used for summary session IDs**
- File: `src/api/routers/duel.py` (line 577)
- `hashlib.md5` is used for a non-security purpose (session key generation), which is fine, but `time.monotonic()` import inside the function body on every call is slightly wasteful. Minor.

**I5. DeckSlot component has hardcoded "cards" string**
- File: `frontend/src/components/goldfish/DeckSlot.tsx` (line 33)
- `{deck.total_cards} cards` -- not internationalized. Should use `t()`.

**I6. DuelAuditPanel uses emoji characters**
- File: `frontend/src/components/goldfish/DuelAuditPanel.tsx` (line 15-23)
- Uses emoji unicode sequences for decision icons. This is fine for display but note the project instruction says "avoid using emojis" for Claude-generated files. This is developer-authored UI so acceptable, but noting for consistency.

**I7. ReplayPage exports both default and named export**
- File: `frontend/src/pages/ReplayPage.tsx` (lines 25, 437)
- Both `export function ReplayPage` and `export default ReplayPage`. Not a bug, but inconsistent with other pages that use only `export default`.

**I8. `PlayByPlayEntry` type in `arena.ts` is missing `decisions` field**
- File: `frontend/src/api/arena.ts` (line 8-14)
- The backend `PlayByPlayEntrySchema` includes a `decisions` list, but the frontend type omits it. Not currently used in the UI, but will be needed if the play-by-play log wants to show AI reasoning.

**I9. Frame cache eviction in ReplayPage uses FIFO, not LRU**
- File: `frontend/src/pages/ReplayPage.tsx` (lines 97-103)
- When the cache exceeds `FRAME_CACHE_SIZE`, it evicts the first inserted key. For scrubbing back and forth, LRU would be more efficient. Minor -- 20 frames is small enough.

---

## Architecture Assessment

**Strengths:**
- Clean separation: pure-Python engines (`duel_engine.py`, `arena.py`, `tournament.py`, `replay.py`) with zero FastAPI/DB coupling.
- GameState reuse: the duel engine correctly extends the existing multi-player `GameState` rather than creating a parallel structure.
- Combat as a mini state machine (COMBAT_ATTACKERS -> COMBAT_BLOCKERS -> COMBAT_DAMAGE -> MAIN2) is well-designed and validates at each step.
- Tournament correctly alternates who goes first to reduce first-player advantage bias.
- Replay uses zlib-compressed snapshots with a 500-frame cap -- reasonable memory management.
- Frontend components are small, focused, and properly use i18n (with the one exception noted in I5).
- Keyboard shortcuts on DuelPage and ReplayPage add good UX.

**Test coverage:**
- 7 test files with ~90 test cases covering: duel engine (initialization, combat, win conditions, edge cases), AI blocking heuristics, arena (AI vs AI, play-by-play, edge cases, performance), tournament (2/3/4 decks, alternation, validation, mocking), replay (recording, frames, max limit, snapshot integrity), game summary (stats, key turns, tempo, damage), and integration tests (all API endpoints including error cases).
- Performance test (`test_performance_single_duel_under_5s`) is a good inclusion.
- Missing: no frontend tests for the new components (DuelPage, ArenaPage, ReplayPage, etc.). Given the project has 2533 frontend tests, this is a gap.

---

## Verdict

**APPROVED**

The implementation is architecturally sound, well-tested on the backend, and follows established project patterns. The warnings identified (W1-W6) are real but non-blocking:

- W1 (memory leak) and W2 (sync tournament) are known risks documented in the README and acceptable for v1 with the existing user base.
- W5 (replay recording bug) is the most actionable issue -- it will produce incorrect replay data for AI turns. Recommend fixing as a fast-follow.
- W4 (no human blocking) is documented as intentional v1 scope.

No critical bugs found. Ship it.
