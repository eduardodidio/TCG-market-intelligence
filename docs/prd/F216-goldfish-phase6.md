# PRD: F216 GoldFish Phase 6 — Triggered Abilities + Multiplayer + Expert AI

## Overview

Phase 6 extends the GoldFish simulator with triggered abilities, static
abilities (lord/anthem buffs), Expert AI difficulty, multiplayer FFA
(3-4 players), and matchup analytics.

## Goals

1. Cards with triggered abilities (ETB, dies, attacks, deals damage,
   upkeep) resolve automatically during gameplay.
2. Static abilities (lord +X/+Y, anthems, keyword grants) apply buffs
   to the board in real time.
3. Expert AI uses trigger-aware spell sequencing and buff-aware combat.
4. Players can run 3-4 player FFA matches with AI opponents.
5. Matchup analytics show deck-vs-deck win rates and meta positioning.

## Non-Goals

- No new database tables (analytics computed from existing game_results).
- No manual multiplayer (all players are AI-controlled).
- No stack/priority system for triggers (effects resolve immediately).

## New Modules

| Module | Purpose |
|--------|---------|
| `triggers.py` | Parse oracle_text → TriggerDef list |
| `static_abilities.py` | Parse oracle_text → StaticAbilityDef list |
| `multiplayer_engine.py` | N-player FFA turn rotation + combat |
| `matchup_analyzer.py` | Win matrix + meta scores from game history |

## New Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/duel/multiplayer` | Run 3-4 player AI FFA |
| GET | `/duel/matchups` | Deck-vs-deck win matrix |
| GET | `/duel/meta-report` | Meta positioning rankings |
| GET | `/duel/matchups/{deck}/trend` | Win rate trend over time |

## New Pages

- **MatchupMatrixPage** (`/matchups`) — Heatmap grid + meta table
- **MultiplayerPage** (`/multiplayer`) — FFA lobby + results display

## Success Metrics

- All 14 tasks implemented across 6 waves
- 60+ new backend tests passing
- 16+ new frontend tests passing
- Expert AI completes turns in <100ms
- Multiplayer FFA completes within max_turns limit
