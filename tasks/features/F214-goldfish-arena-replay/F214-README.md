# F214 — GoldFish Phase 4: Arena + Replay

**Status:** planned
**Priority:** medium-high
**Type:** feature
**PRD:** docs/prd/goldfish-simulator.md (Waves 7-11)

## Summary

Complete the GoldFish simulator with duel engine, AI vs AI arena, replay
system, and UI polish. Phases 1-3 shipped interactive goldfish, Monte Carlo
stats, and AI player (goldfish-only). Phase 4 adds the missing duel
backbone (combat resolution, 2-player turns), then builds arena and replay
on top.

## Context

### What exists (Phases 1-3):
- `game_state.py` — GameState with multi-player support (list[PlayerState])
- `game_actions.py` — 15 actions (draw, play_land, cast, tap, move, etc.)
- `ai_player.py` — Heuristic AI (mulligan, land, spells, attack planning)
- `session_manager.py` — In-memory sessions with 2h TTL
- `goldfish_interactive.py` — 9 REST endpoints (start, action, undo/redo, ai-turn, ai-goldfish)
- `GoldFishPage.tsx` — Full playmat UI with drag-drop, context menu, keyboard shortcuts
- `SimStatsPage.tsx` — Monte Carlo dashboard with 6 Recharts visualizations

### What's missing:
- **Duel engine** — no combat damage resolution, no blocking, no turn alternation
- **AI opponent awareness** — AI only plays goldfish (no blocking decisions)
- **Arena** — no deck selector for matches, no AI vs AI, no tournament
- **Replay** — no timeline scrubber, no step-through, no game summary

## Tasks

| ID  | Description                                        | Wave |
|-----|----------------------------------------------------|------|
| T01 | Duel engine — 2-player turn structure + combat     | 0    |
| T02 | AI blocking + opponent-aware decisions             | 0    |
| T03 | Duel API endpoints                                 | 1    |
| T04 | Duel UI — split playmat (you vs opponent)          | 2    |
| T05 | Deck selector for arena matches                    | 2    |
| T06 | AI vs AI mode with play-by-play                    | 3    |
| T07 | Round-robin tournament engine                      | 3    |
| T08 | Replay timeline scrubber                           | 3    |
| T09 | Game summary report                                | 4    |
| T10 | Arena + Tournament UI page                         | 4    |
| T11 | Replay viewer UI                                   | 4    |
| T12 | Tests — duel engine + arena + replay               | 5    |

## Waves

- **Wave 0** (foundation): T01, T02 — duel engine + AI blocking (parallel)
- **Wave 1** (duel API): T03 — REST endpoints (depends W0)
- **Wave 2** (duel UI + arena selector): T04, T05 — split playmat + deck selector (parallel, depends W1)
- **Wave 3** (arena + replay backend): T06, T07, T08 — AI vs AI + tournament + replay (parallel, depends W2)
- **Wave 4** (summary + UI): T09, T10, T11 — game summary + arena page + replay viewer (parallel, depends W3)
- **Wave 5** (tests): T12 — full test suite (depends W4)

## Architecture Decisions

1. **Duel state reuses GameState** — `GameState.players[0]` = you, `[1]` = AI.
   Turn alternation via `active_player` toggle.
2. **Combat is a mini-state-machine** — declare attackers -> declare blockers
   -> resolve damage. Phases: COMBAT_ATTACKERS -> COMBAT_BLOCKERS -> COMBAT_DAMAGE.
3. **Replay = action log snapshots** — every action already logs to `action_log`.
   Replay stores full snapshot at each action for instant random-access.
4. **Tournament runs server-side** — round-robin of AI vs AI games, returns
   aggregated win rates. No live UI during tournament (too slow).
5. **No new npm deps** — reuse existing components (CardToken, PlaymatZone,
   Recharts). No framer-motion or dnd-kit additions.

## Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Combat resolution is complex (trample, first strike, deathtouch) | High | v1: simple P/T damage only. Keywords tracked but not resolved. |
| AI blocking heuristics are hard to get right | Medium | v1: basic favorable-trade blocking (block if toughness > attacker power) |
| Tournament with 4 decks = 6 matchups x N games = slow | Medium | Cap at 10 games per matchup. Run async. |
| Replay snapshots consume memory | Low | Compress with zlib (already proven in undo/redo). Limit to 200 snapshots. |
