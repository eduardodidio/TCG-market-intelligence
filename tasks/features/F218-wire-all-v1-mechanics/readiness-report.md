# Readiness Report: F218

**Verdict:** READY

**Audited:** 2026-12-28
**Tasks reviewed:** F218-README.md, F218-T01.md through F218-T09.md (9 tasks, 7 waves)

## Checklist

- [x] All tasks have Wave/Status/Dev Notes/Testing
- [x] No file conflicts within Waves
- [x] Dependencies correct
- [x] Wave 0 covers all scaffolding
- [x] Test targets reasonable

## Detailed Findings

### Structure Completeness

All 9 tasks follow the required format:
- **Wave** assigned and consistent with README manifest
- **Status** set to `planned` on every task
- **Dev Notes** include primary file paths and inline code guidance
- **Testing** section with file path and numbered test list (except T09 which is docs-only, correctly noted)

### File Conflict Analysis (per Wave)

| Wave | Tasks | Primary Files | Conflict? |
|------|-------|---------------|-----------|
| 0 | T01, T02 | game_state.py, game_actions.py / triggers.py | None |
| 1 | T03 | duel_engine.py | Solo |
| 2 | T04 | duel_engine.py | Solo |
| 3 | T05 | duel_engine.py | Solo |
| 4 | T06 | duel_engine.py | Solo |
| 5 | T07 | ai_player.py | Solo |
| 6 | T08, T09 | test_duel_mechanics.py / docs/ | None |

The serialization of duel_engine.py (one task per wave) is correctly enforced across Waves 1-4.

### Dependency Chain

```
T01 (W0) --+---> T03 (W1) ---> T04 (W2) ---> T05 (W3) ---> T06 (W4)
T02 (W0) --+                                                    |
                                                   T07 (W5) <---+
                                                      |
                                              T08, T09 (W6) <--- all
```

All dependencies reference tasks in strictly earlier waves. No circular or same-wave dependencies detected.

### Wave 0 Scaffolding

Wave 0 correctly front-loads the two foundational pieces every downstream task needs:
- **T01**: `entered_turn` and `is_token` fields on CardInstance (required by T03-T07)
- **T02**: `normalize_event()` alias map in triggers.py (required by T03 to fix broken ETB triggers)

No missing scaffolding identified.

### Test Count

| Task | Tests | File |
|------|-------|------|
| T01 | 10 | tests/decks/test_game_state_fields.py |
| T02 | 8 | tests/decks/test_trigger_aliases.py |
| T03 | 14 | tests/decks/test_state_based_actions.py |
| T04 | 12 | tests/decks/test_tokens_counters.py |
| T05 | 14 | tests/decks/test_combat_fixes.py |
| T06 | 10 | tests/decks/test_hexproof.py |
| T07 | 12 | tests/decks/test_ai_mechanics.py |
| T08 | 20 | tests/decks/test_duel_mechanics.py |
| T09 | 0 | (docs only) |
| **Total** | **100** | 8 test files |

README target was ~90, actual plan sums to ~100. Reasonable for a wiring feature of this scope.

### Notes (non-blocking)

1. **F217 prerequisite**: F218-README declares dependency on F215, F216, F217. Developers should verify F217 (stack, mana, equipment/aura) is fully merged to `homol` before starting Wave 1, since T03 imports `calculate_static_buffs`, `apply_equipment_buffs`, and `apply_aura_buffs` from those modules.

2. **T04 retroactively simplifies T03 code**: T04 section 5 notes that `_check_state_based_actions` (written in T03) should be simplified once `_get_toughness` includes counters. This is fine since they are sequential waves, but the developer for T04 should be aware.

3. **Line number references**: Several tasks reference specific line numbers in duel_engine.py (e.g., "line ~604", "line ~638"). These are approximate guidance and may drift as earlier waves modify the file. Developers should search for function names rather than relying on line numbers.
