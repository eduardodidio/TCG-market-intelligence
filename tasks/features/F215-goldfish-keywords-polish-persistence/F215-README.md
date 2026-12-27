# F215 — GoldFish Phase 5: Combat Keywords + Polish + Persistence + Advanced AI

**Status:** planned
**Created:** 2026-12-27
**Feature ID:** F215

## Description

Phase 5 of the GoldFish simulator adds:
1. **Combat keyword abilities** parsed from oracle_text and applied in duel_engine
2. **Animation polish** via framer-motion (card transitions, tap rotation)
3. **Persistent game history** (DB table for duel/tournament results, deck leaderboard)
4. **Advanced AI** (intermediate difficulty: threat assessment, hold removal, smart attacks)

## Wave Manifest

### Wave 0: Data pipeline + keyword engine (backend foundation)
- **F215-T01**: Keyword parser + CardInstance enrichment
- **F215-T02**: Game history DB model + repository methods

### Wave 1: Combat keywords in duel engine (backend)
- **F215-T03**: Keyword-aware combat resolution (flying, trample, first strike, deathtouch, lifelink, vigilance, menace, indestructible)

### Wave 2: Advanced AI + persistence endpoints + keyword badges (parallel)
- **F215-T04**: Advanced AI — intermediate difficulty heuristics
- **F215-T05**: Game history API endpoints + save-on-completion hooks
- **F215-T08**: Keyword ability indicators on card tokens (frontend)

### Wave 3: Frontend — animations + leaderboard (parallel)
- **F215-T06**: Framer-motion card animations (DuelPage + ArenaPage)
- **F215-T07**: LeaderboardPage + deck win-rate dashboard

### Wave 4: Integration + mobile polish
- **F215-T09**: Mobile responsive polish (touch zones, compact layout)
- **F215-T10**: Wire keyword display into replay + play-by-play

### Wave 5: Test gaps + docs
- **F215-T11**: Test gap coverage (backend + frontend)
- **F215-T12**: Update PRD, diagrams, README

## Dependencies
- F214 (Phase 4) — duel_engine.py, arena.py, ai_player.py, replay.py, DuelPage, ArenaPage, ReplayPage
- CardRow.oracle_text in DB (exists since F103 catalog)
- framer-motion (new frontend dependency)

## Risks
- Keyword parsing from oracle_text is heuristic — not 100% accurate for edge cases
- framer-motion bundle size (~30KB gzipped) — acceptable for animation quality
- Advanced AI may change duel outcomes — tournament results not backward-comparable
