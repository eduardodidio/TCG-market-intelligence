# F218 Test Plan -- Wire All V1 Mechanics

**Feature:** F218
**Author:** TEA (Test Architect)
**Date:** 2026-12-28
**Target:** ~100 tests across 8 test files
**Scope:** Pure `src/decks/` changes -- no DB, no API, no frontend

---

## 1. Unit Tests by Module

### 1.1 T01 -- CardInstance New Fields

**File:** `tests/decks/test_game_state_fields.py` (NEW, 10 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 1 | `test_card_instance_default_entered_turn_is_zero` | CardInstance() has entered_turn=0 by default |
| 2 | `test_card_instance_default_is_token_is_false` | CardInstance() has is_token=False by default |
| 3 | `test_to_dict_includes_entered_turn` | to_dict() output contains "entered_turn" key with correct value |
| 4 | `test_to_dict_includes_is_token` | to_dict() output contains "is_token" key with correct value |
| 5 | `test_cast_spell_sets_entered_turn` | After cast_spell(), card.entered_turn equals game.turn |
| 6 | `test_play_land_sets_entered_turn` | After play_land(), card.entered_turn equals game.turn |
| 7 | `test_move_card_to_battlefield_sets_entered_turn` | move_card(target_zone="battlefield") sets entered_turn |
| 8 | `test_token_card_instance_has_is_token_true` | Manually created token CardInstance(is_token=True) persists flag |
| 9 | `test_snapshot_roundtrip_preserves_entered_turn` | save_snapshot -> restore_snapshot keeps entered_turn value |
| 10 | `test_snapshot_roundtrip_preserves_is_token` | save_snapshot -> restore_snapshot keeps is_token=True |

**Fixtures needed:** Minimal GameState with one player, basic creature card, basic land card.

---

### 1.2 T02 -- Trigger Event Name Aliases

**File:** `tests/decks/test_trigger_aliases.py` (NEW, 8 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 1 | `test_normalize_event_etb_canonical` | normalize_event("etb") returns TriggerEvent.ETB |
| 2 | `test_normalize_event_enters_the_battlefield_alias` | normalize_event("enters_the_battlefield") returns TriggerEvent.ETB |
| 3 | `test_normalize_event_dies` | normalize_event("dies") returns TriggerEvent.DIES |
| 4 | `test_normalize_event_attacks` | normalize_event("attacks") returns TriggerEvent.ATTACKS |
| 5 | `test_normalize_event_deals_damage` | normalize_event("deals_damage") returns TriggerEvent.DEALS_DAMAGE |
| 6 | `test_normalize_event_upkeep` | normalize_event("upkeep") returns TriggerEvent.UPKEEP |
| 7 | `test_normalize_event_unknown_returns_none` | normalize_event("some_nonsense") returns None |
| 8 | `test_normalize_event_case_insensitive` | normalize_event("ETB"), normalize_event("Etb") both return TriggerEvent.ETB |

**Fixtures needed:** None (pure function tests).

---

### 1.3 T03 -- State-Based Actions + Upkeep Triggers + Loop Guard

**File:** `tests/decks/test_state_based_actions.py` (NEW, 14 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 1 | `test_sba_destroys_zero_toughness_creature` | Creature with base toughness 0 is removed from battlefield |
| 2 | `test_sba_destroys_negative_toughness_creature` | Creature with -1/-1 counters reducing toughness below 0 dies |
| 3 | `test_sba_spares_positive_toughness_creature` | Creature with toughness > 0 survives SBA check |
| 4 | `test_sba_destroys_after_buff_source_removed` | Remove an anthem source, then SBA kills creature that depended on the buff |
| 5 | `test_sba_cleans_token_from_graveyard` | Token in graveyard is removed (tokens cease to exist outside battlefield) |
| 6 | `test_sba_cleans_token_from_exile` | Token in exile is removed |
| 7 | `test_trigger_loop_guard_stops_at_max_depth` | Craft a self-referential trigger scenario; verify depth stops at 100 and logs "trigger_overflow" |
| 8 | `test_trigger_loop_guard_resets_after_resolution` | After a guarded trigger chain completes, _trigger_depth returns to 0; next trigger chain works normally |
| 9 | `test_etb_triggers_fire_after_normalize_fix` | Cast creature with ETB "draw" trigger; verify a card is drawn (was broken before T02/T03 fix) |
| 10 | `test_upkeep_triggers_fire_for_each_permanent` | Place 3 permanents with upkeep triggers, advance_turn; verify all 3 fire |
| 11 | `test_upkeep_trigger_draw_actually_draws` | Permanent with "At the beginning of your upkeep, draw a card" -- hand size increases |
| 12 | `test_sba_runs_after_trigger_effects` | Trigger deals damage to a 1/1; SBA kills it in the same resolution cycle |
| 13 | `test_entered_turn_set_on_stack_resolution` | Creature cast via stack resolves to battlefield with entered_turn = current turn |
| 14 | `test_multiple_sba_casualties_single_check` | Three 1/1 creatures all receive -1/-1 from trigger; all three die in one SBA pass |

**Fixtures needed:** DuelState factory, creature with parsed triggers (ETB draw, upkeep draw), self-triggering creature mock for loop guard test.

---

### 1.4 T04 -- Token Creation + Counter-Aware P/T

**File:** `tests/decks/test_tokens_counters.py` (NEW, 12 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 1 | `test_create_token_trigger_produces_card_instance` | CREATE_TOKEN effect creates a CardInstance on battlefield |
| 2 | `test_created_token_has_is_token_true` | Token's is_token flag is True |
| 3 | `test_created_token_has_correct_power_toughness` | Token's power/toughness strings match the trigger definition (e.g., "1"/"1") |
| 4 | `test_created_token_has_entered_turn` | Token's entered_turn equals current game turn |
| 5 | `test_created_token_type_line` | Token's type_line is "Creature Token" |
| 6 | `test_get_power_includes_plus_counters` | _get_power returns base + number of +1/+1 counters |
| 7 | `test_get_toughness_includes_plus_counters` | _get_toughness returns base + number of +1/+1 counters |
| 8 | `test_minus_counters_reduce_power_toughness` | -1/-1 counters subtract from both power and toughness |
| 9 | `test_multiple_plus_counters_stack` | 3x +1/+1 counters on a 2/2 produce 5/5 |
| 10 | `test_pump_trigger_adds_plus_counters` | PUMP trigger effect adds +1/+1 counter (persistent, not temporary) |
| 11 | `test_plus_counters_persist_across_turns` | Advance turn; +1/+1 counters remain on creature |
| 12 | `test_creature_with_lethal_minus_counters_dies_to_sba` | 2/2 creature with 2x -1/-1 counters reaches 0 toughness and is destroyed by SBA |

**Fixtures needed:** Creature with CREATE_TOKEN trigger definition, bare creature for counter manipulation, DuelState with advance_turn support.

---

### 1.5 T05 -- Combat Fixes (Defender, Summoning Sickness, Trample)

**File:** `tests/decks/test_combat_fixes.py` (NEW, 14 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 1 | `test_summoning_sickness_prevents_attack` | Creature with entered_turn == current turn raises ValueError on declare_attackers |
| 2 | `test_haste_bypasses_summoning_sickness` | Creature with haste keyword can attack on entry turn |
| 3 | `test_creature_attacks_on_subsequent_turn` | Creature with entered_turn < current turn can attack normally |
| 4 | `test_old_creature_entered_turn_zero_can_attack` | Pre-existing creature (entered_turn=0) can always attack (backward compat) |
| 5 | `test_defender_cannot_attack` | Creature with defender keyword raises ValueError on declare_attackers |
| 6 | `test_defender_can_block` | Creature with defender can be assigned as blocker without error |
| 7 | `test_trample_overflow_to_player` | 5/5 trample blocked by 2/2; defending player takes 3 damage |
| 8 | `test_trample_deathtouch_assigns_one_per_blocker` | Trample + deathtouch: 1 to each blocker (lethal with deathtouch), rest to player |
| 9 | `test_non_trample_blocked_no_damage_after_first_strike_kills_blocker` | Non-trample attacker blocked by first-strike blocker that kills attacker's blocker; attacker deals 0 to player |
| 10 | `test_trample_blocked_deals_damage_after_first_strike_kills_blocker` | Trample attacker whose blocker died in first strike still deals full damage to player |
| 11 | `test_summoning_sickness_does_not_prevent_blocking` | Creature with entered_turn == current turn can still be assigned as blocker |
| 12 | `test_mixed_attackers_sickness_rejected_others_valid` | Declare 3 attackers: one with sickness (rejected), two valid (accepted) |
| 13 | `test_vigilance_plus_sickness_still_cannot_attack` | Vigilance does not override summoning sickness |
| 14 | `test_has_summoning_sickness_helper` | _has_summoning_sickness returns correct bool for haste/non-haste/old creatures |

**Fixtures needed:** DuelState with two players, creatures with various keyword combinations, turn counter set to known value.

---

### 1.6 T06 -- Hexproof Targeting Validation

**File:** `tests/decks/test_hexproof.py` (NEW, 10 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 1 | `test_hexproof_blocks_opponent_aura` | attach_aura returns False when opponent tries to enchant hexproof creature |
| 2 | `test_hexproof_allows_own_aura` | Controller can attach own aura to own hexproof creature |
| 3 | `test_trigger_destroy_skips_hexproof_opponent` | DESTROY trigger effect does not select hexproof opponent creature |
| 4 | `test_trigger_destroy_targets_non_hexproof_when_hexproof_exists` | With one hexproof and one non-hexproof opponent creature, DESTROY picks the non-hexproof one |
| 5 | `test_validate_target_false_for_opponent_hexproof` | _validate_target returns False when opponent targets hexproof |
| 6 | `test_validate_target_true_for_controller_hexproof` | _validate_target returns True when controller targets own hexproof |
| 7 | `test_validate_target_true_for_no_hexproof` | _validate_target returns True for creature without hexproof |
| 8 | `test_validate_target_false_for_nonexistent` | _validate_target returns False when target_id not found on any battlefield |
| 9 | `test_hexproof_does_not_prevent_combat_damage` | Hexproof creature still takes combat damage normally (combat is not targeting) |
| 10 | `test_hexproof_creature_can_be_blocked` | Hexproof creature assigned attackers can be blocked normally |

**Fixtures needed:** DuelState with two players, hexproof creature, aura card, trigger-bearing creature with DESTROY effect.

---

### 1.7 T07 -- AI Awareness

**File:** `tests/decks/test_ai_mechanics.py` (NEW, 12 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 1 | `test_ai_skips_summoning_sick_creature` | AI _plan_attacks excludes creature with entered_turn == current_turn and no haste |
| 2 | `test_ai_attacks_with_haste_on_entry_turn` | AI _plan_attacks includes haste creature on entry turn |
| 3 | `test_ai_attacks_creature_from_previous_turn` | Creature with entered_turn < current_turn is included in attacks |
| 4 | `test_ai_skips_defender_creature` | AI _plan_attacks excludes creature with defender keyword |
| 5 | `test_ai_attacks_non_defender_when_defender_present` | With two creatures (one defender, one not), only the non-defender attacks |
| 6 | `test_ai_plans_equipment_to_best_creature` | _plan_equipment assigns equipment to highest-power untapped creature |
| 7 | `test_ai_no_equipment_when_no_creatures` | _plan_equipment returns empty list when no creatures on battlefield |
| 8 | `test_ai_no_equipment_when_all_attached` | _plan_equipment returns empty when all equipment already has attached_to |
| 9 | `test_basic_ai_ignores_equipment` | AI with difficulty="basic" does not call _plan_equipment |
| 10 | `test_plan_attacks_current_turn_zero_backward_compat` | With current_turn=0 (old behavior), all untapped creatures attack |
| 11 | `test_ai_haste_and_sick_mixed` | Two creatures: one haste (attacks), one sick (skipped) |
| 12 | `test_ai_attack_priority_reflects_power` | Creatures sorted by power for attack priority; equipped creature has higher effective power |

**Fixtures needed:** AIPlayer instances at basic/intermediate difficulty, PlayerState with varied creatures (defender, haste, sick, equipped).

---

## 2. Integration Tests

**File:** `tests/decks/test_duel_mechanics.py` (NEW, 20 tests)

### 2.1 Full Turn Cycle with Triggers (4 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 1 | `test_etb_draw_trigger_in_full_duel` | Cast creature with "When ~ enters the battlefield, draw a card"; verify hand size increases by 1 |
| 2 | `test_etb_create_token_in_full_duel` | Cast creature with "When ~ enters the battlefield, create a 1/1 token"; verify token on battlefield with is_token=True |
| 3 | `test_dies_trigger_draw_in_combat` | Creature with "When ~ dies, draw a card" dies in combat; verify card drawn |
| 4 | `test_upkeep_trigger_across_turn_boundary` | Permanent with upkeep trigger; advance turn; verify effect fires before draw step |

### 2.2 Combat with All Keywords (6 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 5 | `test_summoning_sickness_then_attack_next_turn` | Cast creature turn 5; cannot attack turn 5; advance to turn 6; can attack |
| 6 | `test_haste_creature_attacks_and_deals_damage` | Cast haste creature; attacks same turn; defending player life total decreases |
| 7 | `test_defender_excluded_from_combat_attacker_pool` | Defender creature on battlefield; declare_attackers with that creature raises; other creatures attack fine |
| 8 | `test_trample_overflow_full_combat` | 6/6 trample attacks, blocked by 2/3; defending player takes 3 damage, blocker takes 6 (dies) |
| 9 | `test_trample_deathtouch_full_combat` | 3/3 trample+deathtouch attacks, blocked by two 4/4s; 1 damage to each (lethal via deathtouch), 1 to player |
| 10 | `test_hexproof_creature_survives_destroy_trigger` | Opponent triggers "destroy target creature"; hexproof creature is not targeted |

### 2.3 Counters + Tokens in Combat (4 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 11 | `test_plus_counter_increases_combat_damage` | 2/2 with 2x +1/+1 counters attacks unblocked; deals 4 damage to player |
| 12 | `test_minus_counters_kill_before_combat` | 2/2 with 2x -1/-1 counters dies to SBA before combat begins |
| 13 | `test_token_fights_in_combat` | 1/1 token blocks a 1/1 attacker; both die; token cleaned from graveyard by SBA |
| 14 | `test_token_dies_trigger_fires` | Token with a "dies" trigger (edge case); trigger fires, then token removed from graveyard |

### 2.4 Equipment + Aura in Combat (3 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 15 | `test_equipped_creature_boosted_combat_damage` | 2/2 equipped with +2/+2 equipment attacks unblocked; deals 4 damage |
| 16 | `test_equipped_creature_dies_equipment_stays` | Equipped creature dies in combat; equipment remains on battlefield with attached_to cleared |
| 17 | `test_hexproof_blocks_opponent_aura_allows_own` | Opponent aura cannot enchant hexproof creature; controller's aura can |

### 2.5 AI Full Turn (2 tests)

| # | Test Name | Description |
|---|-----------|-------------|
| 18 | `test_ai_full_turn_respects_sickness_and_defender` | AI plans attacks for a turn with mixed creatures; sick and defender creatures excluded |
| 19 | `test_ai_intermediate_equips_before_combat` | Intermediate AI plans equip decision before attack decisions |

### 2.6 Trigger Cascades (1 test)

| # | Test Name | Description |
|---|-----------|-------------|
| 20 | `test_trigger_cascade_stopped_by_loop_guard` | Craft scenario where ETB creates token whose ETB creates token (infinite); verify stops at 100 depth and game continues without crash |

---

## 3. Edge Cases

These are distributed across the test files above but warrant explicit callout:

| Edge Case | Covered In | Test Name |
|-----------|------------|-----------|
| Trigger loop reaching depth 100 | T03 #7, T08 #20 | `test_trigger_loop_guard_stops_at_max_depth`, `test_trigger_cascade_stopped_by_loop_guard` |
| Empty battlefield -- SBA check with no creatures | T03 #3 (implicit) | SBA on empty battlefield is a no-op; add assertion in `test_sba_spares_positive_toughness_creature` with zero creatures variant |
| Zero-toughness token created by trigger | T04 #12 | A 0/0 token created by trigger should immediately die to SBA |
| Creature with non-numeric power (e.g., "*") | T04 #6 | `_get_power` returns 0 for ValueError; already handled but test confirms |
| Token in graveyard from non-combat death | T03 #5 | Token destroyed by trigger effect goes to graveyard, then SBA cleans it |
| Haste + defender (contradictory keywords) | T05 #5 | Defender takes priority -- creature still cannot attack despite haste |
| All opponent creatures have hexproof | T06 #3 | DESTROY trigger with no valid targets does nothing (no crash) |
| Creature with entered_turn=0 (legacy/pre-T01 data) | T05 #4, T07 #10 | Backward compat: entered_turn=0 means "can always attack" |
| normalize_event with empty string | T02 #7 | normalize_event("") returns None |
| +1/+1 and -1/-1 counters on same creature | T04 #8 (extend) | Net effect is correct (e.g., 2/2 + 3x +1/+1 + 1x -1/-1 = 4/4) |
| Equipment with no creatures to equip | T07 #7 | AI returns empty equip plan |
| Token that also has equipment attached | T08 #16 (variant) | Equipment detaches when token dies and is cleaned |

---

## 4. Regression Tests (Backward Compatibility)

These verify that existing behavior is preserved when `enable_stack=False` and `enable_mana=False` (the defaults):

| # | Test | File | Description |
|---|------|------|-------------|
| R1 | `test_plan_attacks_current_turn_zero_backward_compat` | test_ai_mechanics.py | AI with current_turn=0 (the old default) attacks with everything -- no summoning sickness enforced |
| R2 | `test_old_creature_entered_turn_zero_can_attack` | test_combat_fixes.py | Creatures from before T01 (entered_turn=0) are never considered "sick" |
| R3 | `test_snapshot_roundtrip_preserves_entered_turn` | test_game_state_fields.py | Old snapshots without entered_turn field restore gracefully (default 0) |
| R4 | `test_snapshot_roundtrip_preserves_is_token` | test_game_state_fields.py | Old snapshots without is_token field restore gracefully (default False) |
| R5 | `test_normalize_event_unknown_returns_none` | test_trigger_aliases.py | Unknown event names return None (no crash), preserving silent-skip behavior |
| R6 | `test_sba_spares_positive_toughness_creature` | test_state_based_actions.py | Healthy creatures are unaffected by SBA -- game continues as before |
| R7 | `test_plus_counters_persist_across_turns` | test_tokens_counters.py | Counter system does not interfere with games that have zero counters |

---

## 5. Performance Tests

| # | Test | File | Description |
|---|------|------|-------------|
| P1 | `test_trigger_loop_guard_stops_at_max_depth` | test_state_based_actions.py | Verify the loop guard halts in bounded time (100 iterations, not 10,000) -- measure wall time < 1s |
| P2 | `test_sba_on_large_battlefield` | test_state_based_actions.py (add) | Place 50 creatures on each side; run _check_state_based_actions; verify completes in < 100ms |
| P3 | `test_trigger_cascade_stopped_by_loop_guard` | test_duel_mechanics.py | Full cascade scenario completes without timeout; game state remains consistent |

**Note:** Performance assertions should use generous thresholds (10x expected) to avoid flaky CI. The goal is to catch O(n^2) regressions, not micro-benchmark.

---

## 6. Test Data and Common Fixtures

All fixtures go in `tests/decks/conftest.py` or as module-level helpers in each test file.

### 6.1 Card Factories

```python
def _make_creature(
    name: str,
    power: str,
    toughness: str,
    keywords: list[str] | None = None,
    oracle_text: str = "",
    entered_turn: int = 0,
    is_token: bool = False,
    counters: dict | None = None,
    instance_id: str | None = None,
) -> CardInstance:
    """Create a CardInstance creature for testing."""
    ...
```

```python
def _make_land(name: str = "Plains", subtype: str = "Plains") -> CardInstance:
    """Create a basic land CardInstance."""
    ...
```

```python
def _make_equipment(
    name: str,
    power_buff: int,
    toughness_buff: int,
    attached_to: str | None = None,
) -> CardInstance:
    """Create an equipment CardInstance."""
    ...
```

```python
def _make_aura(
    name: str,
    power_buff: int,
    toughness_buff: int,
    attached_to: str | None = None,
) -> CardInstance:
    """Create an aura CardInstance."""
    ...
```

### 6.2 Deck Templates

```python
def _trigger_deck() -> list[dict]:
    """Deck with ETB, dies, upkeep, and attack trigger creatures."""
    # Includes:
    # - "Ravenous Chupacabra" style (ETB destroy)
    # - "Mentor of the Meek" style (ETB draw)
    # - "Doomed Traveler" style (dies: create token)
    # - "Palace Familiar" style (dies: draw)
    # - "Heliod's Pilgrim" style (upkeep draw)
    ...
```

```python
def _keyword_deck() -> list[dict]:
    """Deck with creatures covering all combat keywords."""
    # Includes:
    # - Haste creature
    # - Defender creature
    # - Trample creature
    # - Hexproof creature
    # - First strike creature
    # - Deathtouch + trample creature
    # - Vigilance creature
    ...
```

```python
def _equipment_aura_deck() -> list[dict]:
    """Deck with equipment and aura cards."""
    # Includes:
    # - "Short Sword" (+1/+1 equipment)
    # - "Bonesplitter" (+2/+0 equipment)
    # - "Ethereal Armor" (+1/+1 aura)
    # - Basic creatures and lands
    ...
```

### 6.3 DuelState Factory

```python
def _setup_duel(
    creatures_a: list[CardInstance] | None = None,
    creatures_b: list[CardInstance] | None = None,
    turn: int = 5,
    life_a: int = 20,
    life_b: int = 20,
    enable_stack: bool = False,
    enable_mana: bool = False,
) -> DuelState:
    """Create a DuelState with given creatures pre-placed on battlefields."""
    ...
```

---

## 7. Coverage Target by Task

| Task | Test File | Tests | Key Modules Covered |
|------|-----------|-------|---------------------|
| T01 | `tests/decks/test_game_state_fields.py` | 10 | `game_state.py`, `game_actions.py` |
| T02 | `tests/decks/test_trigger_aliases.py` | 8 | `triggers.py` |
| T03 | `tests/decks/test_state_based_actions.py` | 14 | `duel_engine.py` (_check_state_based_actions, _fire_triggers, advance_turn) |
| T04 | `tests/decks/test_tokens_counters.py` | 12 | `duel_engine.py` (_apply_trigger_effects, _get_power, _get_toughness) |
| T05 | `tests/decks/test_combat_fixes.py` | 14 | `duel_engine.py` (declare_attackers, resolve_combat) |
| T06 | `tests/decks/test_hexproof.py` | 10 | `duel_engine.py` (_validate_target, attach_aura, _apply_trigger_effects) |
| T07 | `tests/decks/test_ai_mechanics.py` | 12 | `ai_player.py` (_plan_attacks, _plan_equipment) |
| T08 | `tests/decks/test_duel_mechanics.py` | 20 | Cross-cutting integration (all modules) |
| T09 | (none -- docs only) | 0 | -- |
| **Total** | **8 files** | **100** | |

### Line Coverage Expectations

- `src/decks/game_state.py` -- new fields: 100% of new code
- `src/decks/game_actions.py` -- entered_turn assignments: 100% of new code
- `src/decks/triggers.py` -- normalize_event + alias map: 100%
- `src/decks/duel_engine.py` -- SBA, loop guard, token creation, counter P/T, combat fixes, hexproof: >= 90% of new/modified lines
- `src/decks/ai_player.py` -- sickness/defender/equipment planning: >= 90% of new/modified lines

---

## 8. Execution Order

Tests should be runnable independently (no inter-file dependencies), but the recommended development order follows the Wave structure:

1. **Wave 0:** Run `test_game_state_fields.py` and `test_trigger_aliases.py` (T01, T02)
2. **Wave 1:** Run `test_state_based_actions.py` (T03)
3. **Wave 2:** Run `test_tokens_counters.py` (T04)
4. **Wave 3:** Run `test_combat_fixes.py` (T05)
5. **Wave 4:** Run `test_hexproof.py` (T06)
6. **Wave 5:** Run `test_ai_mechanics.py` (T07)
7. **Wave 6:** Run `test_duel_mechanics.py` (T08) -- integration, requires all prior code
8. **Full suite:** `pytest tests/decks/ -v --tb=short`

---

## 9. Risks and Mitigations

| Risk | Mitigation |
|------|-----------|
| Trigger loop guard uses global `_trigger_depth` -- not thread-safe | Tests run single-threaded; add `finally` block to always decrement. If parallelism is needed later, switch to contextvars. |
| SBA after every trigger could slow large boards | Performance test P2 catches regressions. SBA is O(n) per player -- acceptable for < 100 permanents. |
| Old snapshots missing new fields (entered_turn, is_token) | Regression tests R3/R4 verify graceful defaults. `setattr(ci, k, v)` pattern in restore_snapshot handles missing keys by using dataclass defaults. |
| Line number drift across waves | Developers should search by function name, not line number. Test assertions use behavior, not implementation details. |
| Combat trample fix may break existing tests | Run full `pytest tests/decks/` after each Wave to catch regressions early. |
