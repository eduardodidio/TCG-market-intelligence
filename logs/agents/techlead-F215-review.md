# Tech Lead Review: F215 -- GoldFish Phase 5

**Feature:** F215 -- Combat Keywords + Polish + Persistence + Advanced AI
**Reviewer:** Tech Lead Agent
**Date:** 2026-12-27
**Verdict:** APPROVED

---

## 1. Architecture

### 1.1 Keyword Parser (`src/decks/keywords.py`)
**Status: Clean**

The keyword parser is a pure module with no DB or framework dependencies. Key design decisions:

- Uses a regex-based approach matching keywords only in the first segment of oracle text (before the first period or newline). This correctly follows MTG card conventions where keyword abilities are listed in the preamble.
- A `rules_indicators` guard filters out false positives from lines containing "target", "gains", "gets", "whenever", etc.
- The `_KEYWORD_ALIASES` dict handles multi-word keywords (`"first strike"` -> `"first_strike"`), and the regex sorts longer phrases first to avoid partial matches.
- `COMBAT_KEYWORDS` is a well-defined constant set covering 16 abilities.
- The `type_line` parameter is accepted but not currently used -- this is acceptable as a future extension point.

### 1.2 CardInstance Enrichment (`game_state.py`, `game_actions.py`)
**Status: Clean**

- `CardInstance.keywords` is a `set[str]` field with `default_factory=set` -- correct immutable default.
- `to_dict()` serializes keywords as `sorted(self.keywords)` -- deterministic output for API responses.
- `build_deck()` calls `parse_keywords(card.get("oracle_text"), card.get("type_line"))` during deck construction, enriching every card instance at creation time. This is the right place for it -- keywords are computed once, not on every combat check.
- `restore_snapshot()` correctly deserializes keywords from `list` back to `set` (line 253-254 of `game_state.py`).

### 1.3 Combat Resolution (`duel_engine.py`)
**Status: Clean, well-structured**

The combat system implements a two-phase damage model:
- **Phase 1 (First Strike):** Only creatures with `first_strike` or `double_strike` deal damage. Destroyed creatures are removed before Phase 2.
- **Phase 2 (Regular):** Remaining creatures deal damage. Creatures with `first_strike` only are skipped (already dealt). Creatures with `double_strike` deal again.

Keyword interactions verified:
- **Flying:** Validation in `declare_blockers` -- only flyers/reach can block flyers. Clean error messages.
- **Trample:** `_assign_attacker_damage_to_blockers` distributes lethal damage to blockers in order, excess goes to defending player. Lifelink is counted for all damage including trample.
- **Deathtouch:** `lethal_amount = 1` when deathtouch is present. Correctly interacts with trample (1 damage = lethal per blocker, rest tramples).
- **Lifelink:** Handled both in `_assign_attacker_damage_to_blockers` (blocked) and `_deal_combat_damage_to_player` (unblocked). No double-counting -- the trample path uses low-level damage and handles lifelink at the end.
- **Vigilance:** Attackers with vigilance skip tapping in `declare_attackers`.
- **Menace:** Validated in `declare_blockers` -- must be blocked by 2+ or not at all.
- **Indestructible:** Checked before adding to destroyed list in both phases.
- **Commander damage:** Correctly tracked for trample excess damage to player.

One minor observation: `_deal_player_damage` (lines 722-753) appears to be dead code -- never called. The active version is `_deal_combat_damage_to_player` (lines 666-712). This is not a bug but could be cleaned up in a future pass.

### 1.4 Intermediate AI (`ai_player.py`)
**Status: Clean**

The intermediate AI adds keyword-aware decision making:
- **Threat assessment:** `_evaluate_threat()` scores creatures with keyword bonuses (flying +5, deathtouch +6, double_strike +8, indestructible +10, commander +20, etc.). Bonuses stack.
- **Smart attacks:** Checks if attackers would die in unfavorable trades. Flying creatures attack over ground-only blockers. Trample creatures attack regardless. Indestructible always attacks. Alpha-strike detection when total power >= opponent life.
- **Smart blocks:** Deathtouch blockers prioritized against big threats. First-strike attackers are not chump-blocked. Indestructible always blocks. Menace attackers get double-blocked with two cheapest by toughness.
- **Hold removal:** Instant removal is held in hand when opponent has threatening creatures (threat >= 8), to be used reactively. Sorcery removal is cast proactively. Commander timing considers opponent's open mana.
- **Routing:** `plan_duel_turn` correctly dispatches to `_plan_duel_turn_intermediate` for intermediate difficulty, while basic difficulty is unchanged (regression protected by test).

### 1.5 Game History Persistence
**Status: Clean**

- `GameResultRow` is a well-designed SQLAlchemy model with appropriate FKs (`user_id` -> `users`, `deck_a_id`/`deck_b_id` -> `decks` with `ondelete="SET NULL"`).
- Repository methods use raw SQL for `get_deck_win_rates` with a UNION ALL + CASE WHEN approach that is dual-dialect compatible (SQLite + PostgreSQL).
- `get_deck_leaderboard` delegates to `get_deck_win_rates` and sorts in Python -- simple and correct.
- Auto-save hooks in `duel.py` are wrapped in try/except with logging -- best-effort persistence that never breaks gameplay.

---

## 2. Tests

### 2.1 Test Results
- **Backend:** 133 tests passed (90s), 0 failures
- **Frontend:** 51 tests passed (2.4s), 0 failures
- **Total:** 184 tests (exceeds the 172 claimed in the checklist)

### 2.2 Backend Test Quality

| Test File | Tests | Quality |
|-----------|-------|---------|
| `test_keywords.py` | 17 | Thorough: basic extraction, rules text filtering, edge cases (None, empty, case-insensitive), build_deck enrichment, to_dict serialization |
| `test_keyword_combat.py` | 20 | Excellent: every keyword tested individually (flying, trample, first_strike, double_strike, deathtouch, lifelink, vigilance, menace, indestructible) + combinations (trample+deathtouch, first_strike+deathtouch, lifelink+trample, multiple keywords, double_strike+trample, multiple blockers) + regression (no-keywords original behavior) |
| `test_keyword_edge_cases.py` | 7 | Good: 0-power deathtouch, 5-keyword creature, indestructible commander damage accumulation, double_strike+trample excess in both phases, lifelink+first_strike death scenario, vanilla creature regression |
| `test_ai_intermediate.py` | 16 | Comprehensive: threat assessment (vanilla, keywords, commander, stacking), spell casting (hold instant removal, cast sorcery, commander timing), attacks (unfavorable trade avoidance, flying over ground, trample attacks, alpha strike, first_strike+deathtouch, indestructible), blocking (deathtouch priority, no chump block first_strike, indestructible always blocks, double-block menace), routing dispatch |
| `test_game_results.py` | 15 | Thorough: CRUD, FK constraints (deck deletion -> SET NULL), filtering (user, game_type, deck_id on both sides), ordering, win rate aggregation, leaderboard sorting, limit parameter, empty results |
| `test_duel_history.py` | 11 | Good API-level tests: empty state, CRUD through endpoints, filtering by game_type/deck_id, limit, auto-save hooks (concede, ai-vs-ai, tournament), deck_ids stored in session |
| `test_keyword_display.py` | 10 | Good: play-by-play keyword inclusion, empty/no keywords, combat log annotations (trample, lifelink, deathtouch, attacker keywords), blocker lifelink |

### 2.3 Frontend Test Quality

| Test File | Tests | Quality |
|-----------|-------|---------|
| `KeywordBadges.test.tsx` | 10 | Thorough: single/multiple badges, +N overflow, empty/undefined input, color classes, unknown keyword fallback, tooltip descriptions |
| `AnimatedCard.test.tsx` | 11 | Excellent: children rendering, tap rotation, untapped state, AnimatePresence wrapping, attack variant, default state, className passthrough, layoutId, initial/exit animations, combined tapped+attacking |
| `LeaderboardPage.test.tsx` | 14 | Comprehensive: breadcrumb, table rendering, headers, recent games, win rate coloring (green/yellow/red), empty state, game type badges, loading state, deck links (with/without id), relative time, error state, winner highlighting |
| `DuelPage.mobile.test.tsx` | 9 | Good: fixed controls, 44px touch targets, responsive grid classes, keyboard hint visibility, hand overflow, opponent collapsible summary, touch-manipulation class, bottom padding |
| `PlayByPlayLog.test.tsx` | 4 | Good: keyword highlighting, plain description, empty state, lifelink keyword highlight |
| `DuelPage.keywords.test.tsx` | 3 | Adequate: verifies keyword badges render on cards with keywords |

---

## 3. Diagrams

### 3.1 F215-architecture.mmd
**Status: Valid Mermaid**

Shows clean separation: `keywords.py` -> `CardInstance.keywords` -> `duel_engine.py` / `ai_player.py` -> `arena.py` -> `replay.py`. Frontend components (`KeywordBadges`, `AnimatedCard`, `LeaderboardPage`) correctly connected. `GameResultRow` -> `repository.py` -> `duel.py` router for persistence.

### 3.2 F215-journey.mmd
**Status: Valid Mermaid**

User journey covers: Select Deck -> Start Duel -> Combat Phase (with keyword branches for flying, trample, first strike, deathtouch) -> Game Over -> Auto-save -> Leaderboard. Clear and accurate.

---

## 4. API Design

**Status: Well-structured**

New endpoints:
- `GET /duel/history` -- paginated, filterable by game_type and deck_id. Correct query params.
- `GET /duel/leaderboard` -- limit parameter, sorted by win_rate DESC.
- `GET /duel/deck/{deck_id}/stats` -- returns zeroes when no games found (graceful degradation).

Route ordering is correct: static endpoints (`/history`, `/leaderboard`, `/deck/{deck_id}/stats`, `/start`, `/ai-vs-ai`, `/tournament`) are either before the `/{sid}/...` parameterized routes or use different HTTP methods, avoiding ambiguity.

Schemas (`GameResultSchema`, `LeaderboardEntrySchema`, `DeckStatsSchema`) are well-defined with appropriate types.

The `_save_game_result` auto-save hook is best-effort (try/except with logging), which is the correct pattern for non-critical persistence.

---

## 5. Frontend Components

### 5.1 KeywordBadges
- Colored pill badges with abbreviations and tooltip descriptions.
- Overflow handling (+N for >3 keywords) with tooltip listing hidden keywords.
- Fallback styling for unknown keywords.
- Used in CardToken, PlayByPlayLog, and ReplayDecisionPanel.

### 5.2 AnimatedCard
- framer-motion wrapper with enter/exit/tap/attack springs.
- `prefers-reduced-motion` support implied (framer-motion respects system settings).
- layoutId support for shared layout animations.
- Combined states (tapped + attacking) work correctly.

### 5.3 LeaderboardPage
- Breadcrumb navigation, loading/error states.
- Win rate coloring (green >60%, yellow 40-60%, red <40%).
- Deck name links to deck detail when deck_id exists.
- Relative time display for recent games.
- Game type badges with distinct colors.

---

## 6. Security

**Status: No issues**

- All new endpoints require authentication via `Depends(require_auth_or_api_key)`.
- No secrets or credentials in any new files.
- Game results are scoped to `user_id` -- users can only see their own history.
- Input validation on `declare_blockers` and `declare_attackers` with proper error messages.
- `_save_game_result` uses try/except to prevent exceptions from leaking internal state.

---

## 7. Issues Found

### Minor Issues (non-blocking)

1. **Dead code in `duel_engine.py`:** `_deal_player_damage` (lines 722-753) appears unused -- the active equivalent is `_deal_combat_damage_to_player`. This was likely an earlier version that was superseded. Consider removing in a cleanup pass.

2. **React DOM warnings in tests:** `DuelPage.mobile.test.tsx` and `DuelPage.keywords.test.tsx` emit warnings about `layout` and `layoutId` props being passed to DOM elements. These are framer-motion props leaking through the mock. Not a production issue (framer-motion handles these correctly in real rendering), but the mock could be improved to suppress these.

3. **MD5 usage for summary session ID:** In `duel.py` line 743, `hashlib.md5` is used to generate a summary session ID. While this is not a security concern (it is not used for authentication or hashing sensitive data), it could be replaced with a simple `uuid.uuid4()` for consistency with other session IDs in the codebase.

### No Critical Issues Found

---

## 8. Final Recommendation

**APPROVED.** The feature is well-implemented with clean separation of concerns, comprehensive test coverage (184 tests, all passing), correct keyword interactions, proper API design, and no security concerns. The minor issues noted above are non-blocking and can be addressed in a future cleanup pass.

The keyword parser is correctly pure (no DB dependency), combat resolution handles all keyword interactions accurately including complex combinations (deathtouch+trample, first_strike+deathtouch, double_strike+trample, lifelink+first_strike), and the intermediate AI makes keyword-aware decisions for both attacking and blocking. The persistence layer is well-designed with appropriate FK constraints and auto-save hooks.
