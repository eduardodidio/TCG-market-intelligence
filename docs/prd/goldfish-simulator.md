# PRD: GoldFish Simulator & AI Duels

**Feature ID:** F200-GoldFish
**Status:** Planning
**Author:** Claude + Eduardo
**Date:** 2026-12-26

---

## 1. Vision

Criar um simulador de GoldFish interativo (estilo EDHCheck/Moxfield) com:
- Playtest visual drag-and-drop com zonas reais (mao, campo, cemiterio, exilio, zona de comando)
- Simulacao Monte Carlo (N jogos automaticos com estatisticas)
- Motor de IA que joga sozinho e pode duelar contra o humano
- Suporte a 4 decks simultaneos (goldfish individual + duelos 1v1)
- Estetica premium: imagens Scryfall, animacoes, dark theme, tap rotation

Referencia visual: EDHCheck deck-tester + Moxfield playtest + Goldfish Lab stats

---

## 2. Inventario Atual

### O que JA existe:
- `src/decks/goldfish.py` — simulador estatistico puro (Monte Carlo), sem UI interativa
- `src/decks/evaluator.py` — avaliacao de deck (curva, cores, tipos, legalidade)
- `src/decks/builder.py` — geracao de decks
- `POST /decks/{id}/goldfish` — endpoint existente (retorna stats agregados)
- `frontend/src/pages/DeckView.tsx` — visualizacao de deck com painel de avaliacao
- `frontend/src/components/DeckEvaluationPanel.tsx` — graficos Recharts
- 6 decks em `decks/decks.txt` (URLs DeckCheck para importar)

### O que FALTA:
- UI interativa de playtest (zonas, drag-and-drop, tap, mulligan)
- Motor de jogo com state machine (fases, prioridade, stack)
- IA que toma decisoes de jogo
- Modo duelo (2 jogadores, humano vs maquina)
- Importador de DeckCheck URLs
- Auditoria/replay de jogadas

---

## 3. Arquitetura Proposta

```
┌─────────────────────────────────────────────────────────┐
│                    FRONTEND (React)                      │
│                                                          │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │  GoldFishPage │  │  DuelPage    │  │  SimStatsPage │  │
│  │  (solitaire)  │  │  (1v1 AI)   │  │  (Monte Carlo)│  │
│  └──────┬───────┘  └──────┬───────┘  └───────┬───────┘  │
│         │                  │                   │          │
│  ┌──────┴──────────────────┴───────────────────┘         │
│  │         PlaymatCanvas (shared)                        │
│  │  ┌─────┐ ┌──────────┐ ┌────┐ ┌──────┐ ┌──────┐      │
│  │  │Hand │ │Battlefield│ │GY  │ │Exile │ │CmdZone│     │
│  │  └─────┘ └──────────┘ └────┘ └──────┘ └──────┘      │
│  │  + DragDrop (dnd-kit) + Tap Animation + Counters     │
│  └──────────────────────────────────────────────────────┘│
│                                                          │
│  ┌──────────────────────────────────────────────────────┐│
│  │  GameStateManager (useReducer)                       ││
│  │  - zones, turn, phase, life, mana pool, stack       ││
│  │  - undo/redo history (immutable snapshots)           ││
│  │  - action log (replay)                               ││
│  └──────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────┘
                           │
                    REST API calls
                           │
┌─────────────────────────────────────────────────────────┐
│                    BACKEND (FastAPI)                      │
│                                                          │
│  ┌──────────────────┐  ┌────────────────────────────┐   │
│  │ DeckCheck Import │  │ Game Engine (pure Python)   │   │
│  │ (scrape/parse)   │  │                              │   │
│  └──────────────────┘  │  ┌─────────────────────┐    │   │
│                         │  │ GameState            │    │   │
│  ┌──────────────────┐  │  │ - zones per player   │    │   │
│  │ Monte Carlo Sim  │  │  │ - turn/phase/stack   │    │   │
│  │ (enhanced)       │  │  │ - triggers queue     │    │   │
│  └──────────────────┘  │  └─────────────────────┘    │   │
│                         │  ┌─────────────────────┐    │   │
│  ┌──────────────────┐  │  │ AIPlayer             │    │   │
│  │ Replay/Audit     │  │  │ - heuristic engine   │    │   │
│  │ (action log)     │  │  │ - priority decisions │    │   │
│  └──────────────────┘  │  │ - combat math        │    │   │
│                         │  └─────────────────────┘    │   │
│                         └────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
```

---

## 4. Features por Fase (Waves)

### FASE 1 — GoldFish Visual Interativo (MVP)
> Prioridade: ALTA | Estimativa: ~15 tasks

**Wave 0: Setup + Import**
- T01: Importar decks do DeckCheck (scrape URL → parse deck list → salvar no DB)
- T02: Parser de deck list generico (txt format: "1x Card Name")
- T03: Schema/endpoint para iniciar sessao de goldfish interativo

**Wave 1: Game State Engine (Backend)**
- T04: `src/decks/game_state.py` — GameState dataclass (zones, turn, phase, life, mana_pool)
- T05: `src/decks/game_actions.py` — Action system (draw, play_land, cast_spell, tap, untap, move_zone, mulligan, next_turn, undo)
- T06: Action log + undo/redo (immutable state snapshots, max 50 history)
- T07: API endpoints: POST /goldfish/start, POST /goldfish/{id}/action, GET /goldfish/{id}/state

**Wave 2: Playmat UI (Frontend)**
- T08: `PlaymatCanvas.tsx` — layout principal (hand bottom, battlefield center, library/gy/exile sides, cmd zone top)
- T09: `CardToken.tsx` — card visual component (Scryfall image, tap rotation 90deg, hover zoom, counters badge)
- T10: Drag-and-drop entre zonas (dnd-kit: hand→battlefield, battlefield→gy, etc)
- T11: `HandZone.tsx` — fanned cards, click to play, right-click context menu
- T12: `BattlefieldZone.tsx` — free-form grid, tap on click, group by type (lands/creatures/other)
- T13: `SideZones.tsx` — library (card count + draw), graveyard (stackable browser), exile, command zone

**Wave 3: Game Controls**
- T14: Turn controls (New Game, Mulligan London, Draw, Next Turn/untap all, Shuffle)
- T15: Counters + Life tracker (life +/-, poison, commander damage, +1/+1 counters on permanents)
- T16: Keyboard shortcuts (D=draw, N=next turn, T=tap, G=graveyard, H=hand, S=shuffle, Ctrl+Z=undo)
- T17: Turn counter + mana pool display (auto-count untapped lands)

---

### FASE 2 — Monte Carlo Avancado + Stats Dashboard
> Prioridade: MEDIA | Estimativa: ~6 tasks

**Wave 4: Enhanced Simulation**
- T18: Upgrade `goldfish.py` — mulligan strategy (London), color-aware mana, castability by color
- T19: Combo detection engine (define combo pieces per deck, track assembly turn)
- T20: Per-card statistics (draw rate, cast rate, avg turn cast, win contribution)

**Wave 5: Stats Dashboard UI**
- T21: `SimStatsPage.tsx` — run N simulations, show results dashboard
- T22: Charts: mana curve by turn (area), castability heatmap, land drop consistency, screw/flood gauge
- T23: Opening hand analyzer — keep/mull decision tree, hand quality distribution histogram

---

### FASE 3 — AI Player + Duelos
> Prioridade: MEDIA-ALTA | Estimativa: ~12 tasks

**Wave 6: AI Engine (Backend)**
- T24: `src/decks/ai_player.py` — AIPlayer class com heuristic decision engine
- T25: AI: mulligan decision (evaluate hand quality, decide keep/mull)
- T26: AI: main phase 1 (play land — choose best land for color fixing, cast ramp first)
- T27: AI: combat (attack with creatures, evaluate profitable attacks based on P/T)
- T28: AI: main phase 2 (cast remaining spells, priority: removal > threats > utility)
- T29: AI: priority/response (decide when to cast instants — counter, removal in response)

**Wave 7: Duel Mode (Backend)**
- T30: `src/decks/duel_engine.py` — DuelState (2 players, shared turn structure, combat damage)
- T31: Turn structure completo (untap → upkeep → draw → main1 → combat → main2 → end)
- T32: Combat resolver (attackers → blockers → damage, trample, first strike, deathtouch)
- T33: API: POST /duel/start, POST /duel/{id}/action, GET /duel/{id}/state

**Wave 8: Duel UI (Frontend)**
- T34: `DuelPage.tsx` — split view (player bottom, opponent top, mirrored playmat)
- T35: AI turn visualization (cards played with delay animation, attack arrows)
- T36: Combat UI (declare attackers → AI blocks → damage resolution, with visual feedback)

---

### FASE 4 — Multi-Deck Arena + Replay
> Prioridade: BAIXA | Estimativa: ~8 tasks

**Wave 9: 4-Deck Arena**
- T37: Deck selector (choose from imported decks for each seat)
- T38: AI vs AI mode (watch 2 AIs duel, with play-by-play commentary)
- T39: Round-robin tournament (4 decks, all combinations, aggregate win rates)

**Wave 10: Replay + Audit**
- T40: Action log viewer (timeline scrubber, step forward/back through game)
- T41: Move audit panel (AI explains why it made each decision)
- T42: Game summary report (key turns, tempo analysis, threat assessment)

**Wave 11: Polish**
- T43: Animacoes (card draw slide, tap rotation spring, play-to-field scale, shuffle scatter)
- T44: Sound effects (optional: draw, tap, life change, combat)
- T45: Mobile responsive (touch drag, swipe zones)

---

## 5. Stack Tecnico

### Frontend (novo)
- **dnd-kit** — drag-and-drop (melhor que react-dnd para perf + touch)
- **framer-motion** — animacoes (tap rotation, card slide, zoom)
- **Recharts** (ja existe) — graficos de simulacao
- **Scryfall API** — imagens de cards (ja integrado via `image_uri`)

### Backend (novo)
- **Game Engine** — pure Python, sem DB (state in-memory por sessao)
- **curl_cffi** (ja existe) — scrape DeckCheck para importar decks
- **Sessions** — Redis ou in-memory dict com TTL (sessoes de jogo)

### Dependencias novas:
- `@dnd-kit/core` + `@dnd-kit/sortable` (frontend)
- `framer-motion` (frontend)
- Nenhuma nova no backend (tudo pure Python)

---

## 6. Modelo de Dados

### GameState (in-memory, nao persiste no DB)

```python
@dataclass
class GameZones:
    library: list[CardInstance]      # deck shuffled
    hand: list[CardInstance]         # cards in hand
    battlefield: list[CardInstance]  # permanents in play
    graveyard: list[CardInstance]    # graveyard
    exile: list[CardInstance]        # exile zone
    command_zone: list[CardInstance] # commander(s)

@dataclass
class CardInstance:
    id: str                  # unique instance ID (uuid)
    card_data: dict          # name, mana_cost, type_line, image_uri, power, toughness
    tapped: bool = False
    counters: dict = {}      # {"+1/+1": 2, "loyalty": 3}
    face_down: bool = False
    owner: int = 0           # player index

@dataclass
class PlayerState:
    zones: GameZones
    life: int = 40           # Commander default
    poison: int = 0
    mana_pool: dict = {}     # {"W": 0, "U": 0, ...}
    commander_damage: dict = {}  # {opponent_id: damage}

@dataclass
class GameState:
    players: list[PlayerState]
    turn: int = 0
    active_player: int = 0
    phase: str = "precombat_main"  # untap|upkeep|draw|precombat_main|combat|postcombat_main|end
    stack: list[CardInstance] = []
    action_log: list[Action] = []
    history: list[bytes] = []  # compressed snapshots for undo
```

### Action (command pattern)

```python
@dataclass
class Action:
    type: str        # draw|play_land|cast|tap|untap|move|mulligan|next_turn|attack|block|resolve
    player: int
    card_id: str | None = None
    source_zone: str | None = None
    target_zone: str | None = None
    targets: list[str] = []  # target card IDs
    metadata: dict = {}      # extra data (damage amount, counter type, etc)
    timestamp: float = 0
    ai_reasoning: str = ""   # AI explains its decision (for audit)
```

---

## 7. API Endpoints (novos)

### GoldFish Interativo
```
POST   /api/v1/goldfish/start          — inicia sessao (deck_id) → session_id + initial state
POST   /api/v1/goldfish/{sid}/action   — executa acao → new state
GET    /api/v1/goldfish/{sid}/state    — estado atual
POST   /api/v1/goldfish/{sid}/undo     — desfaz ultima acao
POST   /api/v1/goldfish/{sid}/redo     — refaz acao desfeita
DELETE /api/v1/goldfish/{sid}          — encerra sessao
```

### Duelos
```
POST   /api/v1/duel/start             — inicia duelo (deck_ids[2], ai_config) → session_id
POST   /api/v1/duel/{sid}/action      — acao do jogador humano
POST   /api/v1/duel/{sid}/ai-turn     — trigger AI para jogar seu turno → actions[]
GET    /api/v1/duel/{sid}/state       — estado do duelo
GET    /api/v1/duel/{sid}/log         — log de acoes completo
```

### Import
```
POST   /api/v1/decks/import-deckcheck — importa deck de URL DeckCheck
POST   /api/v1/decks/import-txt       — importa de texto livre
```

### Simulacao Avancada
```
POST   /api/v1/goldfish/{deck_id}/simulate-advanced — Monte Carlo com stats estendidos
GET    /api/v1/goldfish/{deck_id}/card-stats         — estatisticas per-card
```

---

## 8. UI Wireframes (texto)

### GoldFish Page Layout
```
┌─────────────────────────────────────────────────────┐
│  [< Back]  Turn 4 · Main Phase 1    [Undo][Redo]   │
│  Life: 40  Mana: RRR2  Cards in Library: 86        │
├─────────────────────────────────────────────────────┤
│                                                      │
│  ┌─ Command Zone ─────────────────────────────────┐ │
│  │  [Lathliss, Dragon Queen]                      │ │
│  └────────────────────────────────────────────────┘ │
│                                                      │
│  ┌─ Battlefield ──────────────────────────────────┐ │
│  │  LANDS:     [Mountain][Mountain][Mountain]      │ │
│  │             [Sol Ring·T]                        │ │
│  │  CREATURES: [Dragonspeaker Shaman]              │ │
│  │  OTHER:     [Dragon Tempest]                    │ │
│  └────────────────────────────────────────────────┘ │
│                                                      │
│  ┌─ Graveyard ─┐  ┌─ Exile ─┐  ┌─ Library ──────┐ │
│  │  (0 cards)  │  │ (0)     │  │  86 cards      │ │
│  │  [Browse]   │  │ [Browse]│  │  [Draw] [Scry] │ │
│  └─────────────┘  └─────────┘  └────────────────┘ │
│                                                      │
├─────────────────────────────────────────────────────┤
│  ┌─ Hand (4 cards) ──────────────────────────────┐  │
│  │ [Terror of  [Hellkite  [Big     [Skred]       │  │
│  │  the Peaks]  Courser]   Score]                 │  │
│  └───────────────────────────────────────────────┘  │
├─────────────────────────────────────────────────────┤
│  [New Game] [Mulligan] [Draw] [Next Turn] [Shuffle] │
│  [D]raw [N]ext [T]ap [G]raveyard [H]and [S]huffle  │
└─────────────────────────────────────────────────────┘
```

### Duel Page Layout
```
┌─────────────────────────────────────────────────────┐
│  ┌─ OPPONENT (AI) ────────────────── Life: 38 ────┐ │
│  │  CMD: [Atraxa, Praetors' Voice]                │ │
│  │  FIELD: [Forest·T][Plains][Swamp] [Sylvan Lib] │ │
│  │  HAND: [?][?][?][?][?]  (5 cards, face down)  │ │
│  └────────────────────────────────────────────────┘ │
│                                                      │
│  ═══════════ COMBAT ZONE (attackers/blockers) ═════ │
│                                                      │
│  ┌─ YOU ──────────────────────────── Life: 40 ────┐ │
│  │  FIELD: [Mountain][Mountain][Sol Ring·T]        │ │
│  │         [Dragonlord's Servant]                  │ │
│  │  CMD: [Lathliss, Dragon Queen]                  │ │
│  │  HAND: [Terror..][Hellkite..][Big Score][Skred] │ │
│  └────────────────────────────────────────────────┘ │
│                                                      │
│  [Pass Priority] [Attack All] [End Turn] [Concede]  │
└─────────────────────────────────────────────────────┘
```

---

## 9. AI Player Design

### Niveis de Dificuldade
1. **Basico** — joga terrenos, ataca com tudo, conjura na curva (sem blefe)
2. **Intermediario** — avalia trades de combate, segura removal, faz tempo plays
3. **Avancado** — threat assessment, sequencing otimizado, bluff removal

### Heuristicas Core (v1 = Basico)
```
MULLIGAN:
  - Manter se 2-4 terrenos + pelo menos 1 spell castavel nos turns 1-3
  - Mulligan se 0-1 terrenos ou 6+ terrenos

MAIN PHASE 1:
  1. Jogar terreno (priorizar cor que falta, depois utility lands)
  2. Conjurar ramp (Sol Ring, signets, mana rocks)
  3. Conjurar commander se possivel
  4. Conjurar ameacas (maior P/T ou maior impacto primeiro)

COMBAT:
  - Atacar com todas criaturas que tem P > 0
  - (v2: calcular trades favoraveis, evitar suicidio)

MAIN PHASE 2:
  - Conjurar remaining spells (removal, enchantments, etc)

BLOCKING (quando defendendo):
  - Bloquear se defender morre mas bloqueia dano letal
  - (v2: avaliar P/T trades, double blocks)
```

### Auditoria
Cada acao da IA grava `ai_reasoning`:
```json
{
  "action": "cast",
  "card": "Sol Ring",
  "ai_reasoning": "Turn 1 ramp: Sol Ring provides +2 mana acceleration. Best play available with 1 land in play."
}
```

---

## 10. Plano de Execucao (BlackHawk Waves)

### Fase 1 — GoldFish Visual (MVP)
| Wave | Tasks | Deps | Parallelismo |
|------|-------|------|-------------|
| W0   | T01-T03 (import + setup) | nenhuma | 3 paralelas |
| W1   | T04-T07 (game engine backend) | W0 | 4 paralelas |
| W2   | T08-T13 (playmat UI) | W1 | 6 paralelas |
| W3   | T14-T17 (controls + polish) | W2 | 4 paralelas |

### Fase 2 — Monte Carlo Stats
| Wave | Tasks | Deps | Parallelismo |
|------|-------|------|-------------|
| W4   | T18-T20 (enhanced sim) | W1 | 3 paralelas |
| W5   | T21-T23 (stats UI) | W4 | 3 paralelas |

### Fase 3 — AI + Duelos
| Wave | Tasks | Deps | Parallelismo |
|------|-------|------|-------------|
| W6   | T24-T29 (AI engine) | W1 | 6 paralelas |
| W7   | T30-T33 (duel engine) | W6 | 4 paralelas |
| W8   | T34-T36 (duel UI) | W7+W2 | 3 paralelas |

### Fase 4 — Arena + Replay
| Wave | Tasks | Deps | Parallelismo |
|------|-------|------|-------------|
| W9   | T37-T39 (multi-deck) | W7 | 3 paralelas |
| W10  | T40-T42 (replay) | W7 | 3 paralelas |
| W11  | T43-T45 (polish) | all | 3 paralelas |

**Total: 45 tasks, 12 waves, 4 fases**

---

## 11. Criterios de Aceite (por fase)

### Fase 1 (MVP GoldFish)
- [ ] Importar pelo menos 1 deck do DeckCheck com sucesso
- [ ] Abrir goldfish, ver mao inicial com imagens Scryfall
- [ ] Mulligan London funciona (draw 7, put N back)
- [ ] Drag card da mao pro campo, card aparece no battlefield
- [ ] Tap/untap com click (rotacao 90 graus animada)
- [ ] Next Turn: untap all + draw + incrementa turno
- [ ] Undo/redo funciona (pelo menos 10 acoes)
- [ ] Keyboard shortcuts (D, N, T, G, H, S, Ctrl+Z)
- [ ] Mana pool auto-calculado (terrenos untapped)
- [ ] Dark theme, imagens Scryfall, animacoes suaves

### Fase 2 (Stats)
- [ ] Rodar 1000 simulacoes em < 5 segundos
- [ ] Dashboard com graficos de mana por turno, screw/flood, castability
- [ ] Opening hand analyzer mostra distribuicao de qualidade

### Fase 3 (Duelos)
- [ ] IA joga sozinha um goldfish completo (10 turnos) sem erro
- [ ] Duelo humano vs IA com combate funcional
- [ ] IA explica cada decisao no log de auditoria

### Fase 4 (Arena)
- [ ] Selecionar 2 decks, ver IA vs IA com play-by-play
- [ ] Round-robin 4 decks gera ranking de win rate
- [ ] Replay permite navegar turno a turno

---

## 12. Riscos e Mitigacoes

| Risco | Impacto | Mitigacao |
|-------|---------|-----------|
| DeckCheck bloqueia scraping | Alto | Fallback: import manual via txt/paste |
| Game engine complexa demais | Alto | Comeca simples (sem stack/priority), adiciona incrementalmente |
| IA muito burra | Medio | v1 aceita IA basica, evolui com heuristicas |
| Performance drag-and-drop com 100 cards | Medio | Virtualizacao (render so visivel), dnd-kit e performatico |
| State sync frontend/backend | Medio | Backend e source of truth, frontend otimistic updates com reconciliacao |
| Regras de MTG sao infinitas | Alto | NAO implementar regras completas — foco em "goldfish assistido" onde o jogador controla, engine apenas faz bookkeeping |

---

## 13. Decisao Arquitetural Chave

**Game Engine: Frontend-first vs Backend-first?**

Recomendacao: **Hibrida**
- **Frontend** gerencia o state do goldfish interativo (rapido, sem latencia, offline-capable)
- **Backend** roda simulacoes Monte Carlo (CPU-intensive, 1000+ jogos)
- **Backend** roda a IA (decisoes complexas, auditoria server-side)
- **Frontend** renderiza acoes da IA recebidas via API

Isso permite goldfish instantaneo (tudo local) + IA server-side (escalavel).

---

### FASE 5 — Combat Keywords + Polish + Persistence + Advanced AI
> Status: SHIPPED | 2026-12-27 | F215

**Wave 12: Keyword Engine + Data Pipeline**
- T01: Keyword parser (src/decks/keywords.py) — extracts 16 combat keywords from oracle_text
- T02: GameResultRow model + repository methods (save, query, leaderboard)

**Wave 13: Keyword-Aware Combat**
- T03: resolve_combat() rewrite — flying/reach, trample, first/double strike, deathtouch, lifelink, vigilance, menace, indestructible. Two-phase damage (first strike then regular).

**Wave 14: Advanced AI + Persistence + Frontend**
- T04: Intermediate AI — threat assessment, hold removal, smart attacks/blocks, keyword-aware
- T05: Game history API (GET /history, /leaderboard, /deck/{id}/stats) + auto-save hooks
- T08: KeywordBadges component — colored pills on card tokens

**Wave 15: Animations + Leaderboard**
- T06: framer-motion AnimatedCard (enter/exit/tap/attack springs, reduced-motion)
- T07: LeaderboardPage (deck rankings + recent games, i18n en/pt-BR)

**Wave 16: Polish + Integration**
- T09: Mobile responsive (touch targets 44px, collapsible opponent, fixed controls)
- T10: Keywords in play-by-play + combat logs + replay panels

---

### Fase 5 (Keywords + Polish) — Acceptance Criteria
- [x] 11 keyword abilities affect combat resolution
- [x] AI uses intermediate difficulty with keyword-aware decisions
- [x] Game results persist to DB, queryable via API
- [x] Deck leaderboard shows win rates
- [x] Card animations (framer-motion) on duel/arena pages
- [x] Mobile responsive with 44px touch targets
- [x] Keywords shown on card tokens and in play-by-play
