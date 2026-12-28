# QA Report: F218

**Verdict:** PASS

**QA Agent:** Claude Opus 4.6
**Date:** 2026-12-28
**Feature:** F218 -- Wire All V1 Mechanics (13 tasks, 9 waves)

---

## Test Results

### Backend (`tests/decks/`)

```
316 passed in 3.86s
```

All 316 tests across 15 test files passed. Zero failures, zero errors.

Test files attributable to F218:

| File | Focus |
|------|-------|
| `test_card_instance_fields.py` | T01: entered_turn, is_token, to_dict, snapshot |
| `test_trigger_normalize.py` | T02: event alias map, normalize_event |
| `test_state_based_actions.py` | T03: SBA toughness check, token cleanup, loop guard, upkeep triggers |
| `test_tokens_counters.py` | T04: CREATE_TOKEN, +1/+1 / -1/-1 counters in P/T |
| `test_combat_fixes.py` | T05: summoning sickness, defender, trample overflow |
| `test_hexproof.py` | T06: _validate_target, hexproof/shroud, aura fizzle |
| `test_ai_mechanics.py` | T07: AI sickness, defender, equipment planning |
| `test_duel_mechanics_integration.py` | T08: cross-cutting integration scenarios |
| `test_win_conditions.py` | T10: poison>=10, infect, toxic, decked out |
| `test_mana_phase.py` | T11: mana drain on phase transition |
| `test_alternate_win.py` | T13: WIN_GAME/LOSE_GAME trigger effects |

### Duel Regression Tests (full suite)

```
155 passed, 5805 deselected in 86.54s
```

All 155 duel-related tests pass across the full test suite (including pre-existing F215/F216/F217 tests). No regressions detected.

### Frontend (`PhaseIndicator.test.tsx`)

```
20 passed in 1.63s
```

All 20 PhaseIndicator tests pass, including the parametric `it.each(ALL_PHASES)` test that validates all 12 phases render human-readable labels.

---

## Manual Validation

### 1. Full Turn Cycle

**Verified in `advance_turn` (line 586-647).**

- Toggle active player, increment turn, reset phase to MAIN1
- Untap all permanents, clear temporary pump counters
- Fire upkeep triggers for all permanents (line 616-617), then SBA (line 618)
- Draw a card; if library empty, opponent wins (decked out, line 632-645)
- Mana pool emptied at turn start when `mana_enabled=True` (line 603-604)

**Result:** CORRECT. The sequence is untap -> upkeep triggers -> SBA -> draw. Mana drains both at turn start and at phase transitions via `_transition_phase`.

### 2. ETB Chain (Token Cascading)

**Verified in `create_token_on_battlefield` (line 375-404) and `_fire_triggers` (line 72-107).**

- `create_token_on_battlefield` sets `is_token=True`, `entered_turn=game.turn`
- Calls `_fire_triggers(state, "etb", token, player_idx)` at line 403
- If that token has an ETB that creates another token, it re-enters `_fire_triggers`
- Global `_trigger_depth` counter (line 69) caps at `MAX_TRIGGER_DEPTH = 100` (line 87-93)
- Counter is in a `try/finally` block (lines 95-107) -- exception-safe, always decrements

**Result:** CORRECT. Cascading ETBs fire recursively through the same `_fire_triggers` entry point. Loop guard at depth 100 prevents infinite loops. After resolution, `_check_state_based_actions` runs (line 259).

### 3. Combat with All Keywords

**Verified in `_assign_attacker_damage_to_blockers` (line 1629-1736) and `_deal_combat_damage_to_player` (line 1739-1821).**

- **Flying:** Validated in `declare_blockers` (line 1014-1020) -- only flying/reach can block flyers
- **Trample:** Remaining damage after assigning lethal to each blocker goes to defending player (line 1683-1714)
- **Deathtouch:** Only 1 damage needed per blocker as lethal (line 1664)
- **Deathtouch+Trample:** 1 damage to each blocker, rest tramples -- correct MTG interaction
- **Lifelink:** Total damage tracked, controller gains life for all damage dealt including trample (line 1721-1734)
- **First strike:** Two-phase combat resolution -- Phase 1 (first/double strike) at line 1081-1170, Phase 2 (regular) at line 1172-1278
- **Double strike:** Deals damage in both phases; `atk_has_ds` correctly bypasses the "already dealt in FS" skip (line 1194, 1224, 1266)
- **Indestructible:** Creatures survive lethal damage (line 1152, 1247, 1679)
- **Defender:** Cannot attack (line 942-944); can block (no restriction in `declare_blockers`)
- **Summoning sickness:** `_has_summoning_sickness` (line 498-507) checks `entered_turn >= current_turn` with haste bypass
- **Vigilance:** Creature does not tap when attacking (line 951)
- **Menace:** Must be blocked by 2+ creatures (line 1024-1029)

**Result:** CORRECT. All keyword interactions are properly implemented in combat.

### 4. Infect Combat

**Verified in `_deal_combat_damage_to_player` (line 1755-1768) and `_assign_attacker_damage_to_blockers` (line 1669-1674).**

- **Infect to player:** Poison counters instead of life loss (`player.poison += damage`, line 1757)
- **Infect to creature:** -1/-1 counters instead of regular damage (`blocker.counters["-1/-1"] += damage_to_blocker`, line 1671)
- **Infect trample:** Poison overflow to player (line 1688-1701)
- **Toxic:** Normal damage + 1 poison (`player.life -= damage` then `player.poison += 1`, lines 1771, 1785)

**Result:** CORRECT. Infect gives poison to players and -1/-1 counters to creatures. Toxic gives normal damage plus 1 poison.

### 5. Win Conditions

**Verified in `check_win_condition` (line 1287-1350) and `_apply_trigger_effects` (lines 220-256).**

- **Life <= 0:** line 1302
- **Poison >= 10:** line 1316
- **Commander damage >= 21:** line 1334
- **Decked out:** In `advance_turn`, line 632-645 (cannot draw)
- **WIN_GAME trigger:** line 220-243 -- sets `state.winner`, `state.game_over`, `game.game_over`, returns early. Conditional check (`value > 0` for life threshold) at line 222-232
- **LOSE_GAME trigger:** line 245-256 -- opponent wins, returns early

**Result:** CORRECT. All five win conditions are checked. WIN_GAME/LOSE_GAME effects terminate the effect loop with early return.

### 6. Backward Compatibility

**Verified in `initialize_duel` (line 520-583) and `_has_summoning_sickness` (line 498-507).**

- `enable_stack=False` (default, line 527) -- stack is None, spells resolve immediately
- `enable_mana=False` (default, line 528) -- `_transition_phase` is a no-op (line 56)
- `entered_turn=0` default (line 71) -- `0 >= current_turn` is false for `current_turn >= 1`, so no summoning sickness
- `is_token=False` default (line 72) -- existing cards unaffected
- `setattr(ci, k, v)` pattern in `restore_snapshot` (line 324) gracefully handles missing new fields (uses dataclass defaults)
- AI `_can_attack` with `current_turn=0` (line 459): `0 > 0` is false, so sickness check skipped (backward compat)

**Result:** CORRECT. Games without stack/mana work exactly as before. Legacy cards (entered_turn=0) never have summoning sickness.

### 7. Frontend PhaseIndicator

**Verified in `PhaseIndicator.tsx` (54 lines).**

- `PHASE_CONFIG` has entries for all 12 phases: untap, upkeep, draw, main1, combat_begin, combat_attackers, combat_blockers, combat_damage, combat_end, main2, end, cleanup
- `ALL_PHASES` exported as `Object.keys(PHASE_CONFIG)` (12 entries)
- Fallback for unknown phase: shows `?` icon and raw phase name (line 30)
- Mana drain indicator conditionally shown when `manaPoolEmpty` is true (line 43-51)
- All elements have `data-testid` attributes for testing
- Tests parametrically verify all 12 phases render non-empty human-readable labels

**Result:** CORRECT. All 12 MTG phases are represented with distinct icons, colors, and human-readable labels.

---

## Coverage Gaps

1. **Minor:** No explicit test for `_deal_player_damage` (line 1830), the older non-combat damage helper. This is a pre-existing function, not new to F218. Not blocking.

2. **Minor:** No test for the `ward` keyword logging path (line 487-493) in `_validate_target`. Ward is logged as a warning but not enforced in V1. This is by design.

3. **Minor:** Infect trample commander damage tracking (line 1716-1719) has no dedicated test, though it follows the same pattern as normal commander damage tracking which is well-tested.

4. **Cosmetic:** The test plan specified ~100 tests; actual count is 316 (including pre-existing tests). F218-specific tests total approximately 141 across 11 new test files, exceeding the target.

---

## Bugs Found

**None.** No bugs were found during manual code review or test execution.

---

## Recommendation

**Ship as-is.** F218 is a thorough and well-implemented feature that correctly wires all V1 game mechanics:

- **316/316 backend tests pass** (zero failures)
- **20/20 frontend tests pass** (PhaseIndicator)
- **155/155 duel regression tests pass** (no regressions)
- All 7 manual validation scenarios verified correct by code review
- Backward compatibility is preserved with explicit defaults and guard conditions
- Trigger loop guard is exception-safe with try/finally and 100-depth cap
- Combat keyword interactions (flying, trample, deathtouch, lifelink, first/double strike, infect, toxic, menace, defender, haste, vigilance, indestructible, hexproof) are all correctly implemented
- Win conditions cover all 5 scenarios (life, poison, commander, deck-out, trigger effects)

The two low-priority issues from the tech lead review (global `_trigger_depth` thread safety, `_apply_trigger_effects` size) are acceptable for V1 and tracked for the multiplayer engine refactor.
