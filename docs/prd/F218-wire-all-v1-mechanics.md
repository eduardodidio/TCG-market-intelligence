# F218 -- Wire All V1 Mechanics into GoldFish Duel Engine

## Problem

The GoldFish simulator had parsers for triggers, tokens, counters, combat keywords,
equipment/aura attachment, and state-based actions, but these mechanics were not
active during actual gameplay. Triggers parsed from oracle text never fired, tokens
were never created by effects, +1/+1 counters had no impact on combat damage,
summoning sickness was not enforced, and hexproof/shroud did not block targeting.

## Solution

Wire all parsed V1 mechanics into the duel engine's game loop so they execute
during real gameplay:

1. **Triggers** (ETB / dies / attacks / upkeep) -- `_fire_triggers()` calls
   `resolve_triggers()` at each game event. Effects are applied via
   `_apply_trigger_effects()` with a loop guard of 100 to prevent infinite chains.

2. **Token Creation** -- `CREATE_TOKEN` trigger effects call
   `create_token_on_battlefield()`, which produces a `CardInstance(is_token=True)`
   and fires its own ETB triggers (loop guard protects against recursion).

3. **+1/+1 Counters** -- `add_counters()` persists counters on `CardInstance`.
   `_get_power()` and `_get_toughness()` now incorporate counter values so combat
   damage is counter-aware.

4. **Combat Keywords** -- `resolve_combat()` applies trample (overflow damage to
   defending player), lifelink (controller gains life equal to damage dealt),
   deathtouch (any damage is lethal), first strike / double strike (two-phase
   damage resolution).

5. **Summoning Sickness & Defender** -- `declare_attackers()` validates that
   creatures have been on the battlefield since before the current turn and do not
   have the defender keyword.

6. **Hexproof / Shroud** -- `_validate_target()` checks hexproof and shroud before
   allowing aura attachment, equipment targeting, or spell targeting from opponents.

7. **State-Based Actions** -- `_check_state_based_actions()` runs after every
   trigger resolution and combat step. Destroys creatures with toughness <= 0,
   cleans up tokens in graveyards, and fires dies triggers for destroyed creatures.

8. **AI Awareness** -- AI player updated to account for triggers when sequencing
   plays, evaluate equipment attachment value, and respect hexproof when targeting.

## Key Decisions

| Decision | Rationale |
|----------|-----------|
| Loop guard at 100 triggers | Prevents infinite ETB/token loops while allowing deep chains |
| +1/+1 counters are persistent | Matches MTG rules; counters stay until creature leaves battlefield |
| Tokens cleaned by SBA | Tokens that leave the battlefield are removed from all zones |
| Hexproof blocks opponent targeting only | Controller can still target own hexproof creatures |
| SBA runs after every trigger batch | Ensures toughness-based destruction happens before next trigger |

## Success Metrics

- All 10+ V1 mechanics functional during gameplay
- ~100 new backend tests covering trigger firing, token creation, counter math,
  combat keyword interactions, targeting validation, and SBA loops
- 0 regressions in existing duel/goldfish test suites
- Trigger resolution completes within loop guard (no infinite loops)
- AI correctly sequences trigger-producing plays

## Out of Scope

- Planeswalker loyalty abilities
- Stack-based timing for activated abilities (uses simplified resolution)
- Ward cost enforcement (only hexproof/shroud implemented)
- Replacement effects (e.g., "If a creature would die, exile it instead")
- Complex trigger ordering choices (APNAP simplified to sequential)

## Files Changed

### New Files
- `docs/diagrams/F218-architecture.mmd` -- Component/data-flow diagram
- `docs/diagrams/F218-journey.mmd` -- BPMN-style user journey
- `docs/prd/F218-wire-all-v1-mechanics.md` -- This PRD

### Modified Files
- `src/decks/duel_engine.py` -- Trigger firing hooks, token creation, SBA loop,
  counter-aware P/T, combat keyword resolution, targeting validation
- `src/decks/game_state.py` -- CardInstance fields (counters, is_token, entered_turn)
- `src/decks/ai_player.py` -- Trigger-aware sequencing, equipment evaluation
- `src/decks/triggers.py` -- resolve_triggers integration, effect application
- `src/decks/keywords.py` -- _has_keyword used for defender/hexproof/shroud checks
- `src/api/routers/duel.py` -- Updated response schemas for trigger events
- `tests/` -- ~100 new test functions across multiple test files
- `README.md` -- F218 entry added
