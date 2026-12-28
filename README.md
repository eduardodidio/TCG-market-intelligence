# TEDHC Market

**TEDHC Market** (Trading Elder Dragon Highlander Cards) is a price data
collector for trading card games, starting with **Magic: The Gathering**
on the Brazilian market (MYP Cards).

## Clone to Run

```bash
git clone https://github.com/eduardodidio/tcg-market-intelligence.git
cd tcg-market-intelligence

# Mac
./bin/bootstrap-mac.sh

# Linux
./bin/bootstrap-linux.sh

# Or manually
make setup
make test
make run-backfill SET=dominaria-remastered LIMIT=5
```

## What it does

- Discovers all Magic cards available on MYP Cards (~48 pages of sets)
- Collects current prices (min, average, TCG Player reference)
- Collects historical price data (up to 3 years, weekly resolution)
- Stores everything in Neon PostgreSQL with full idempotency (no duplicate observations)
- Handles errors gracefully — failed cards are logged and can be retried
- Architecture supports adding new sources (Liga Magic, Scryfall, etc.)
- Computes analytics indicators: moving averages, ATH/ATL, volatility, momentum
- **Ban List (F41)**: centralized format legality data synced from Scryfall.
  Browse banned/restricted cards per format, search by name, view legality
  badges on card detail pages. CLI `banlist-sync` and API `POST /banlist/sync`
  for automated updates.
- **Ban History (F43)**: chronological ban/unban timeline page at
  `/banlist/history` with format and date range filters, month-grouped events,
  and offset pagination. Card-specific ban history section on collection card
  detail pages (lazy-loaded, collapsible). Price impact analysis stub endpoint
  (`GET /banlist/impact/{card_id}`) returns `data_available=false` until
  future price integration.
- **F213 Backlog Sprint** — 21 tasks across 4 Waves:
  - **Price History**: variant-aware history API (`/api/v1/price-history/`),
    per-card and per-entry endpoints with metrics, forward-fill backfill
    with 30-day cap, integrated PriceChart with variant badge + sources.
  - **Wishlist & Trades**: sort by name/price/date, alert shortcut per card,
    current price display. Trade matching with duplicates/theyHave/theyWant tabs.
  - **Admin Operations**: DB stats dashboard (table sizes, sync dates, connection
    info), snapshot-prices job trigger, audit log with filters + pagination.
  - **Collection**: "cards without acquisition price" dashboard CTA, inline
    acquisition price edit on grid tiles.
  - **Accessibility**: `alertdialog`/`dialog` roles on modals, `progressbar`
    on set completion, `aria-labels` throughout.
  - **i18n**: 150+ hardcoded strings wrapped, 14 new keys (en + pt-BR).
- **GoldFish Simulator** (F200 + F213 + F215) — Interactive MTG playtesting engine:
  - **Phase 1 — Interactive GoldFish** (F200): Visual solitaire playtest with drag-and-drop zones (hand, battlefield, graveyard, exile, command zone), London mulligan, tap/untap animations, keyboard shortcuts, Scryfall card images.
  - **Phase 2 — Monte Carlo Stats** (F213): Advanced simulation with 1000-game Monte Carlo, mana curve analysis, castability heatmap, opening hand analyzer, per-card statistics dashboard.
  - **Phase 3 — AI Player + Duels** (F200): Heuristic AI engine with mulligan decisions, combat math, priority system. 1v1 duel mode (human vs AI) with full turn structure and combat resolution. AI audit trail with reasoning for every decision.
  - **Phase 4 — Arena + Replay** (F213): Multi-deck arena (AI vs AI with play-by-play), round-robin tournaments, action log viewer with timeline scrubber, game summary reports.
  - **Phase 5 — Combat Keywords + Polish** (F215): 11 keyword abilities (flying, trample, first strike, deathtouch, lifelink, vigilance, menace, indestructible, hexproof, reach, double strike) with two-phase combat damage. Intermediate AI with threat assessment and smart blocking. Persistent game history with deck leaderboard. Card animations via framer-motion. Mobile responsive with touch-optimized controls.
  - **Phase 6 — Triggered Abilities + Multiplayer + Expert AI** (F216): Triggered abilities (ETB, dies, attacks, deals damage, upkeep) parsed from oracle text and resolved during gameplay. Static abilities (lord/anthem +X/+Y, keyword grants) with on-demand buff calculation. Expert AI difficulty with trigger-aware sequencing, lord timing, and removal holding. Multiplayer FFA engine (3-4 players) with turn rotation, defender targeting AI, elimination tracking, and commander damage. Matchup analytics with deck-vs-deck win matrix, meta positioning scores, and win-rate trends over time. New pages: MatchupMatrixPage, MultiplayerPage. New endpoints: POST /duel/multiplayer, GET /duel/matchups, GET /duel/meta-report, GET /duel/matchups/{deck}/trend.
  - **Phase 7 — Stack + Priority, Mana System, Enchantments & Artifacts** (F217): Stack + Priority system (LIFO spell resolution, instant-speed responses, counterspells), colored mana system (land production, mana cost validation, auto-tap algorithm), enchantments & artifacts (auras, equipment, attach/detach, stat bonuses). 3 new modules, 4 API endpoints, 4 frontend components. Backward compatible.
  - **F218 GoldFish V1 Mechanics**: Wired all gameplay mechanics -- triggers (ETB/dies/attacks/upkeep), token creation, +1/+1 counters in combat, trample overflow, state-based actions, summoning sickness, defender/hexproof enforcement, equipment/aura attachment. ~100 new tests.

## Quick Start

```bash
# Install dependencies and create virtual environment
make setup

# Run tests to verify everything works
make test

# Dry run — test with 5 cards, no database writes
make run-backfill SET=dominaria-remastered LIMIT=5 DRY_RUN=1

# Real backfill — collect a specific set
make run-backfill SET=dominaria-remastered

# Incremental update — fetch recent data for known cards
make run-update

# Retry failed cards
python -m src.cli.main retry-failed
```

## Commands

| Command | Description |
|---------|-------------|
| `backfill` | Full collection: discover cards + fetch all history |
| `update` | Incremental: fetch recent data for known cards only |
| `retry-failed` | Reprocess previously failed cards |
| `snapshot-prices` | Daily price snapshot from JSON-LD on product pages |
| `scan` | Trigger a collection price scan with optional filters |
| `scan-history` | List past scan runs with metrics |
| `update-exchange-rate` | Fetch USD/BRL exchange rate from BCB PTAX |
| `schedule-list` | List scheduled scans (filter by `--status`) |
| `schedule-add` | Create a scheduled scan (name, cron, type) |
| `schedule-remove` | Remove a scheduled scan by ID |
| `analyze list` | List all cards with observation counts |
| `analyze card <id>` | Compute analytics for a single card by external ID |
| `canonize-all` | Bulk-canonize all unlinked collection entries |
| `backup-r2` | _(deprecated — Neon PostgreSQL handles persistence)_ |
| `restore-r2` | _(deprecated — Neon PostgreSQL handles persistence)_ |
| `daily-snapshot` | Record one daily price observation per card (idempotent) |
| `backfill-snapshots --days N [--dry-run]` | Forward-fill missing daily snapshots for the last N days; `--dry-run` only counts, no writes |
| `bats/daily-snapshot.bat` | Windows Task Scheduler entry point for `daily-snapshot` (manual/backfill fallback — the primary snapshot runs automatically at the end of `liga-sweep`) |
| `process-deck-suggestions [--limit N] [--provider cli\|api] [--dry-run]` | Process pending deck suggestion requests with Claude (F172); `--dry-run` only counts pending requests |
| `bats/deck-suggestions.bat` | Windows Task Scheduler entry point (daily, e.g. 03:00) for `process-deck-suggestions --limit 10` |
| `collect-metagame [-f modern] [--limit 20] [--dry-run] [--no-cache]` | Collect the top metagame decks per format from EDHREC/MTGTop8 (F173); `-f` repeatable (default: all formats) |
| `bats/collect-metagame.bat` | Windows Task Scheduler entry point (weekly, e.g. Monday 06:00) for `collect-metagame --limit 20` |

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--db` | `DATABASE_URL` env var or `sqlite:///tcg_market.db` | Database connection string |
| `--set` | all sets | Only collect from this set slug |
| `--limit` | unlimited | Max cards to process |
| `--dry-run` | off | Don't write to database |
| `--delay` | 1.0 | Seconds between requests |
| `--history-days` | 1095 | Days of price history to fetch |
| `--concurrency` | 3 | Max concurrent cards during backfill |
| `--no-resume` | off | Re-process all cards (skip resume logic) |
| `--source` | `myp` | Data source (for analyze commands) |
| `--price-field` | `median_price` | Price field to analyze (for analyze card) |

## Project Structure

```
src/
  domain/          Domain models and interfaces
    models.py      CardIdentity, SourceCard, HistoricalPrice, etc.
    interfaces.py  CardSourceProvider abstract interface
  providers/
    myp/           MYP Cards provider implementation
      provider.py  HTTP client, discovery, price fetching
  parsers/
    myp.py         HTML + JSON-LD parsers for MYP Cards
  database/
    models.py      SQLAlchemy table definitions
    repository.py  CRUD operations with idempotency
  collectors/
    backfill.py    Orchestration: discover -> collect -> persist
  analytics/
    indicators.py  Pure analytics: MA, ATH/ATL, volatility, momentum
  api/
    app.py         FastAPI application factory
    deps.py        Dependency injection (get_db)
    jobs.py        In-memory job tracker
    routers/       Route handlers (cards, sets, market, collect)
    schemas/       Pydantic request/response models
  cli/
    main.py        Click CLI entry point

tests/
  fixtures/        Saved HTML responses for offline tests
  unit/
    test_analytics_models.py   Domain model tests (11)
    test_backfill.py           Concurrency/resume tests (11)
    test_cli_analytics.py      CLI analyze commands (8)
    test_indicators.py         Analytics functions (48)
    test_parsers.py            HTML/JSON-LD parsing (18)
    test_repository.py         DB upsert/batch tests (12)
    test_repository_queries.py Price series queries (10)
  integration/
    test_collector_pipeline.py Full pipeline tests (10)
```

## Data Model

```
cards                    Canonical card identity
  game, name_en, name_pt, set_code, collector_number

source_cards             Card as seen by a specific source
  source, external_id, sku, url, card_id

price_observations       Immutable weekly price snapshots
  source, external_id, observed_at (unique)
  median_price, tcg_price, last_sold_price, quantity_available

collection_errors        Failed collection attempts (for retry)
  source, external_id, url, error_type, error_message, resolved

exchange_rates           Daily USD/BRL exchange rates
  rate_date (unique), from_currency, to_currency, rate, source
```

## REST API

Start the API server:

```bash
# Via CLI
python -m src.cli.main serve

# Or directly with Uvicorn
python -m uvicorn src.api.app:create_app --factory --host 0.0.0.0 --port 8000
```

Auto-generated interactive docs are available at `/docs` (Swagger UI) and
`/redoc` (ReDoc) once the server is running.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/api/v1/cards` | List cards (filter: `game`, `set`, `name`; cursor pagination) |
| GET | `/api/v1/cards/{id}` | Card detail with linked source cards |
| GET | `/api/v1/cards/{id}/history` | Price history (period: `30d`, `90d`, `180d`, `1y`, `3y`) |
| GET | `/api/v1/sets` | List sets with card counts |
| GET | `/api/v1/market/movers` | Top gainers and losers (period: `7d`, `30d`, `90d`) |
| GET | `/api/v1/market/stats` | Aggregate market statistics |
| POST | `/api/v1/collect/backfill` | Trigger backfill job (async, requires API key) |
| POST | `/api/v1/collect/update` | Trigger update job (async, requires API key) |
| GET | `/api/v1/collect/health` | Collection pipeline health (last run, stale cards, errors) |
| GET | `/api/v1/collection/{id}` | Collection entry detail (metadata, price history, external links) |
| POST | `/api/v1/collection/snapshot-prices` | Trigger daily JSON-LD price snapshot (async, requires API key) |
| POST | `/api/v1/scans` | Trigger a collection price scan with filters (async, requires API key) |
| GET | `/api/v1/scans` | List scan history with pagination |
| GET | `/api/v1/scans/{id}` | Scan detail with error summary |
| GET | `/api/v1/scans/{id}/stream` | SSE stream of scan progress events (auth via `?token=`) |
| POST | `/api/v1/schedules` | Create a scheduled scan (requires JWT) |
| GET | `/api/v1/schedules` | List user's scheduled scans |
| GET | `/api/v1/schedules/{id}` | Scheduled scan detail |
| PATCH | `/api/v1/schedules/{id}` | Update/pause/resume a schedule |
| DELETE | `/api/v1/schedules/{id}` | Delete a scheduled scan |
| POST | `/api/v1/schedules/{id}/trigger` | Trigger immediate scan run |
| GET | `/api/v1/exchange-rates/current` | Current USD/BRL exchange rate |
| GET | `/api/v1/exchange-rates/history` | Exchange rate history (query: `days`) |
| POST | `/api/v1/exchange-rates/refresh` | Fetch latest rate from BCB (requires API key) |
| POST | `/api/v1/deck-suggestions` | Request a deck suggestion (format, commander, colors, archetype, notes; requires JWT) |
| GET | `/api/v1/deck-suggestions` | List the user's suggestion requests (filter: `status`) |
| GET | `/api/v1/deck-suggestions/{id}` | Suggestion detail, including the result when `done` |
| POST | `/api/v1/deck-suggestions/{id}/save` | Save a finished suggestion as a deck (idempotent) |
| DELETE | `/api/v1/deck-suggestions/{id}` | Delete a request while still `pending` |
| GET | `/api/v1/meta-decks/formats` | Formats with collected metagame: deck count and latest snapshot date |
| GET | `/api/v1/meta-decks` | Top metagame decks for a format, priced in BRL (query: `format` (required), `snapshot_date`, `limit` 1–50, `offset`); `owned_pct` when logged in |
| GET | `/api/v1/meta-decks/{id}` | Metagame deck detail with the priced decklist and owned quantities |

All responses use a standard envelope: `{"data": ..., "meta": {...}, "errors": []}`.
Every response includes a `X-Request-ID` header and `meta.request_id` for tracing.

**Authentication:** The collect endpoints (`backfill`, `update`) are protected by
an API key via the `X-API-Key` header. Set the `TCG_API_KEY` environment variable
to enable the guard. When `TCG_API_KEY` is unset, the guard is a no-op (dev mode).

## Data Source: MYP Cards

- Editions discovery via `/magic/edicoes?page={n}` (48 pages)
- Card listing per set via `/magic/{set-slug}`
- Card details via JSON-LD structured data on product pages
- Price history via `window.precoChartConfig` on `/magic/preco/{id}/{slug}?dias={n}`
- Supported periods: 30, 90, 180, 365, 1095 days
- Data resolution: weekly
- Uses `curl_cffi` with Chrome TLS fingerprint impersonation (Cloudflare)

## Running Tests

```bash
make test       # runs pytest with verbose output
make lint       # runs ruff check
make format     # runs ruff format
```

## Documentation

| Document | Description |
|----------|-------------|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | System layers and data flow |
| [SETUP.md](docs/SETUP.md) | Installation and first run |
| [DEVELOPMENT.md](docs/DEVELOPMENT.md) | Coding conventions and workflow |
| [DATA_SOURCES.md](docs/DATA_SOURCES.md) | Data source details (MYP Cards) |
| [DATABASE.md](docs/DATABASE.md) | Schema and idempotency strategy |
| [API.md](docs/API.md) | Planned REST API surface |
| [ROADMAP.md](docs/ROADMAP.md) | Feature roadmap |
| [DECISIONS.md](docs/DECISIONS.md) | Architecture Decision Records index |
| [SECURITY.md](docs/SECURITY.md) | Security policies |
| [CONTRIBUTING.md](docs/CONTRIBUTING.md) | How to contribute |
| [AI_CONTEXT.md](docs/AI_CONTEXT.md) | Context for AI agents |

## Limitations

1. History resolution is weekly (not daily)
2. Maximum history depth is ~3 years (1095 days)
3. Cards with very few sellers may not have price history
4. Card names from JSON-LD are in Portuguese; EN names need search API enrichment
5. Cloudflare protection requires TLS fingerprint impersonation (`curl_cffi`)
6. No public API — data extracted from HTML + JSON-LD + inline JavaScript

## Shipped

### F01 — MYP Cards Backfill: Dominaria Remastered (2026-08-18)

Full backfill of the Dominaria Remastered (DMR) set was executed and validated:

- 30 cards collected, 0 failures
- 1889 price observations stored (date range: 2023-08-20 → 2026-08-16)
- Idempotency verified (re-run inserts 0 new observations)
- Incremental `update` command functional
- All 27 unit tests green

### F02 -- Project Reproducibility & Living Documentation (2026-08-18)

- Makefile with setup/test/lint/format/clean targets
- Bootstrap scripts for Mac and Linux
- Complete pyproject.toml with build-system metadata
- .env.example with all environment variables
- 11 living documentation files under docs/
- ADR-0002: Web stack decision (FastAPI, proposed)
- Architecture and journey diagrams for F02

### F03 -- Analytics Engine (2026-08-18)

Pure-function analytics engine for TCG price data with CLI integration:

- **Moving Averages** -- MA(7), MA(30), MA(90) simple moving averages
- **Price Extremes** -- All-Time High and All-Time Low with dates
- **Volatility** -- Standard deviation and coefficient of variation (30-day window)
- **Momentum** -- Rate of change (%) and trend direction (up/down/flat, 7-day window)
- CLI commands: `analyze list` (browse cards) and `analyze card <id>` (full report)
- All arithmetic uses `Decimal` for financial precision
- Zero side effects -- pure functions, no database imports in analytics module

Example usage:

```bash
# List available cards
python -m src.cli.main analyze list

# Analyze a specific card
python -m src.cli.main analyze card 12345

# Analyze using a different price field
python -m src.cli.main analyze card 12345 --price-field tcg_price
```

### F04 -- Collector Scaling (2026-08-18)

Prepared the collector pipeline to scale from 30 cards to the full MYP catalog:

- **Batch upsert** -- `INSERT ON CONFLICT DO NOTHING` replaces per-row SELECT+INSERT
- **Concurrent processing** -- `asyncio.Semaphore` with configurable concurrency (default 3)
- **Resume capability** -- skips cards already collected, resumable after interruption
- **Integration tests** -- 10 tests covering full pipeline (backfill, update, retry-failed)
- CLI flags: `--concurrency` and `--no-resume`
- 131 total tests (105 original + 26 new), 0 lint errors

### F06 -- REST API (2026-08-18)

FastAPI-based REST API exposing all collected data over HTTP:

- **8 endpoints** under `/api/v1`: cards (list, detail, history), sets, market (movers, stats), collect (backfill, update)
- Standard envelope format (`data`, `meta`, `errors`) on all responses
- Request ID middleware for tracing (`X-Request-ID` header)
- CORS middleware enabled, exception handlers for validation/HTTP/internal errors
- Cursor-based pagination on card listing
- Auto-generated OpenAPI docs at `/docs` and `/redoc`
- In-memory job tracker for async collection tasks
- Integration tests with seeded data covering all endpoints
- Architecture and journey diagrams

### F07 -- Front-end Dashboard (2026-08-18)

React SPA for visualizing TCG price data from the REST API:

- **4 pages**: Dashboard (KPIs + movers preview), Cards (search/filter/pagination),
  Card Detail (interactive price history chart), Market Movers (gainers/losers tables)
- **Tech stack**: Vite 6, React 19, TypeScript 5.8, Tailwind CSS, Recharts, React Router v7
- **Dark theme** by default, responsive layout (desktop + tablet)
- **Typed API client** with fetch wrapper, debounced search, cursor-based pagination
- **Component tests** with Vitest + React Testing Library
- Vite dev server proxies `/api` to FastAPI backend -- no CORS setup needed
- Architecture and user journey diagrams under `docs/diagrams/`

Running the front-end:

```bash
# Start the API server first (from project root)
python -m src.cli.main serve

# Then start the front-end (in a separate terminal)
cd frontend
npm install
npm run dev
# Open http://localhost:5173
```

### F08 -- Data Enrichment (2026-08-19)

Fixed data quality issues discovered during manual testing of the F07 dashboard:

- **UTF-8 encoding fix** -- resolved double-encoding of Portuguese card names
  (e.g., "ContramaÃÂ§ica" now correctly displays "Contramagica") in both the
  parser/provider pipeline and existing DB data via migration script
- **Movers default period** -- changed Dashboard movers from 7d to 30d so that
  price changes are non-zero with weekly-resolution data
- **Collection expansion** -- backfill script for multiple popular Magic sets
  beyond the initial Dominaria Remastered dataset
- **15 new encoding tests** added; total backend tests now 405, frontend 165

### F09 -- Scheduled Collection & Observability (2026-08-19)

Automated daily price collection with pipeline observability and API security:

- **Health endpoint** -- `GET /api/v1/collect/health` returns last collection
  timestamp, stale cards count, recent error count, and overall status
  (`healthy`, `stale`, or `error`)
- **API key protection** -- POST collect endpoints (`backfill`, `update`) now
  require an `X-API-Key` header when `TCG_API_KEY` env var is set; no-op guard
  in dev mode when unset
- **Cron trigger script** -- `scripts/cron_update.sh` calls the update endpoint
  with the API key, logs results to `logs/cron/`, and exits with meaningful
  status codes for cron/scheduler integration
- **Dashboard freshness indicator** -- Dashboard page shows "Last updated: X ago"
  derived from the health endpoint, with graceful degradation if unreachable
- Scheduling docs for Linux/Mac (crontab) and Windows (Task Scheduler)
- Architecture and journey diagrams under `docs/diagrams/`

### F10 -- Collection-Centric Pivot (2026-08-19)

Pivoted the platform from a generic market scanner to a personal collection
tracker. The user's imported collection is now the source of truth -- the
database tracks only cards the user owns, and the dashboard shows
collection-specific intelligence (portfolio value, coverage, per-card images).

- **Collection import** -- CSV import into `user_collection` table with
  set code, collector number, quantity, quality, language, and rarity
- **Match report** -- `match-report` CLI command runs a dry-run search
  against MYP Cards and reports matched/ambiguous/unmatched coverage
  before any destructive operations
- **DB maintenance** -- `db-backup` creates timestamped database backups;
  `db-cleanup` removes cards, source_cards, and price_observations not
  linked to the user's collection (with automatic backup)
- **Sync pipeline** -- `sync-collection` CLI command orchestrates search,
  match, card detail fetch, price history fetch, and DB upsert for each
  collection card; also available as `POST /api/v1/collection/sync`
- **Collection API** -- `GET /api/v1/collection` lists collection cards
  with latest prices and Scryfall image URLs; `GET /api/v1/collection/summary`
  returns portfolio KPIs
- **Dashboard collection KPIs** -- shows unique cards, total copies,
  estimated portfolio value, and coverage percentage
- **Scryfall HD images** -- Card Detail and My Collection pages display
  card artwork via Scryfall's redirect API
- **Set code normalization** -- all set codes normalized to lowercase
  across import, matching, and storage
- Architecture decision: [ADR-0004](docs/adr/0004-collection-centric-pivot.md)

### F11 -- Post-F10 Operationalization (2026-08-20)

Operationalized the production database after F10 and cleaned up tech debt:

- **Parser fix** -- `parse_search_results()` field names updated to match
  MYP's current API (`idproduto`/`nomeenproduto`/`slugnomeenproduto`),
  with backward-compatible fallback chain
- **Match report** -- 94.7% match rate (519/548 collection cards found on MYP)
- **Collection sync** -- 124 cards linked to collection entries; however,
  MYP price history pages no longer serve data (0 new observations --
  blocker for future price collection features)
- **Tech debt** -- extracted shared `_row_to_entry` converter, moved raw
  SQLAlchemy from router to `Repository.get_collection_total_value()`,
  removed dead `BASE_URL` constant
- **Tests:** 616 backend + 187 frontend, 91.44% coverage

### F12 -- JSON-LD Price Snapshot (2026-08-20)

Daily price collection from public JSON-LD product data, replacing the
auth-walled price history endpoint that MYP Cards locked down on 2026-08-20:

- **Parser** -- `parse_jsonld_price()` extracts `price`, `currency`, and
  `availability` from the `@type: Product` / `offers.price` JSON-LD block
  on MYP product pages (public, no auth required)
- **Provider** -- `fetch_current_price()` fetches a product page and returns
  a `JsonLdPrice` dataclass
- **Snapshot collector** -- `src/collectors/snapshot_prices.py` iterates
  linked collection entries, checks idempotency (skip if card+date already
  has a snapshot), and stores observations with `source="jsonld_snapshot"`
- **CLI** -- `python -m src.cli.main snapshot-prices` with `--limit`,
  `--dry-run`, `--delay`, `--concurrency` options
- **API** -- `POST /api/v1/collection/snapshot-prices` endpoint with API key
  auth, runs as background job
- **Cron** -- `scripts/cron_update.sh` now calls snapshot-prices after the
  existing daily update
- **Frontend** -- PriceChart handles sparse data (fewer than 2 points)
  gracefully with an empty-state message

Price history builds organically: after 7 daily runs, charts show trends;
after 30 days, analytics (MA, ATH/ATL, volatility) have sufficient data.

### F13 -- Collection Scans (2026-08-20)

Unified scan orchestrator with filter support (by collection, set, format,
rarity, or custom card list). Each scan run is persisted with full metrics
(cards total/processed/failed, observations saved) for auditing and
historical analysis.

- **Scan orchestrator** -- `src/collectors/scan.py` replaces ad-hoc
  snapshot/sync commands with a structured, trackable scan model
- **Filters** -- scans can target a specific set code, format, rarity,
  or an explicit list of card IDs
- **Persistent tracking** -- new `scan_runs` table stores every execution
  with status, timestamps, filter JSON, and card count metrics
- **CLI** -- `scan` (trigger with filters) + `scan-history` (view past runs)
- **API** -- `POST /api/v1/scans` (trigger), `GET /api/v1/scans` (list),
  `GET /api/v1/scans/{id}` (detail with error summary)
- **Frontend** -- Price Scans page with trigger form and history table

### F15 -- Collection Display Fixes (2026-08-20)

Three display fixes for the collection experience:

- **Variant card images** -- MYP uses non-standard set codes for variant
  printings (borderless, extended art, showcase, Secret Lair). A mapping
  utility (`set_code_map`) translates these to Scryfall-compatible codes
  so card images load correctly. Three-tier resolution: static lookup
  table, Secret Lair regex, prefix-stripping heuristic.
- **BRL currency indicator** -- Sidebar now shows the Brazilian flag and
  "BRL" label so users always know the active currency.
- **Collection card detail view** -- New `/collection/:id` route with
  dedicated detail page. Shows collection metadata (quantity, quality,
  language, extras), card image, latest price, price chart (if linked),
  source links, and external links (Scryfall, LigaMagic). Eliminates
  dead-end navigation for unlinked cards.

### F16 -- Explore Cards Sorting (2026-08-21)

Added sorting controls to the My Collection page so users can reorder
their cards by different criteria:

- **Sort fields**: Name (A-Z / Z-A), Set, Card Number, Date Added
  (Newest / Oldest), Price (High-Low / Low-High)
- **Backend sorting** for name, set, number, and date added via
  `sort_by` and `sort_dir` query parameters on `GET /api/v1/collection`
- **Client-side sorting** for price (avoids JOIN overhead; null prices
  pushed to end)
- **Offset pagination** replaces cursor-based pagination for stable
  sort ordering (backward-compatible: cursor param still works)
- **URL-persisted sort state** via query parameters (`?sort=...&dir=...`)
- **SortSelect component** -- reusable dropdown with configurable options

### F17 -- Set Symbol Icons (2026-08-21)

Replaced text-based set filter chips on the My Collection page with
Scryfall set symbol SVG icons:

- **Set icon utility** -- `scryfallSetIconUrl()` builds Scryfall SVG URLs
  with MYP variant set code mapping (reuses existing `mapToScryfallSetCode`)
- **SetIconFilter component** -- compact icon buttons with tooltips (full
  set name on hover), highlight ring on selection, text fallback on SVG
  load error
- **Simplified labels** -- set filter options now show just the set name
  (icon conveys the code visually)

### F20 -- Card Grid Size Control (2026-08-21)

Added a 3-option grid size toggle (Small / Medium / Large) to the
collection page, persisted in localStorage:

- **useGridSize hook** -- reads/writes grid size preference to
  `localStorage` with `"md"` default and invalid-value fallback
- **GridSizeToggle component** -- accessible button group with SVG grid
  density icons, `aria-pressed` states, and cyan highlight on active
- **Dynamic grid layout** -- both skeleton and card grids use Tailwind
  classes from `GRID_SIZE_CONFIG`; Small mode shows compact cards
  (name + price only), Large mode shows full card info
- **Persistent preference** -- grid size survives page reload

### F22 -- Authentication (Login Area) (2026-08-21)

Added user authentication with email+password and JWT-based sessions.
Collection and scan endpoints are now protected by user auth:

- **User model** -- new `users` table with email, display name, avatar URL,
  auth provider (email/google/microsoft/apple), provider ID, password hash,
  and active flag. BCrypt password hashing via `bcrypt` library.
- **JWT tokens** -- HS256 access tokens (30 min) and refresh tokens (7 days)
  via `python-jose`. Secret via `TCG_JWT_SECRET` env var (auto-generated in dev).
- **Auth API** -- `POST /api/v1/auth/register`, `/login`, `/refresh`, `/logout`,
  `GET /api/v1/auth/me`. OAuth endpoints (`/{provider}`, `/{provider}/callback`)
  return 501 until provider credentials are configured.
- **Dual auth** -- protected endpoints accept EITHER JWT (browser users) OR
  X-API-Key (cron/CLI). In dev mode (no `TCG_API_KEY` set), unauthenticated
  access falls through for backward compatibility.
- **Frontend auth** -- `AuthProvider` context, `useAuth()` hook, Login page
  with email/password form and mode toggle (sign in / create account),
  `ProtectedRoute` component guarding `/collection` and `/scans` routes.
- **Layout updates** -- sidebar shows real user name + sign-out button when
  authenticated, or sign-in link when not. Nav items conditionally visible.
- **Collection migration** -- `migrate-user` CLI command moves collection
  entries from old user ID to new user ID.
- **OAuth placeholder** -- Google, Microsoft, Apple OAuth buttons present
  but disabled (configuration-only; full flow requires setting env vars).

### F18 -- Multi-Currency Support (BRL + USD) (2026-08-21)

Added support for viewing all prices in either BRL or USD, with real-time
currency conversion using BCB PTAX exchange rates:

- **Exchange rate storage** -- new `exchange_rates` table with daily
  USD/BRL rates. ExchangeRateRow model with unique date constraint and
  upsert support.
- **BCB PTAX client** -- async client (`src/providers/bcb/client.py`)
  fetches daily rates and date ranges from the Brazilian Central Bank
  API. Returns `ExchangeRate` domain objects.
- **CurrencyConverter service** -- read-time conversion with per-request
  cache. Divides BRL prices by the exchange rate for the observation
  date. Falls back to closest previous business day when exact date has
  no rate. Returns null when no rate data exists.
- **CLI** -- `update-exchange-rate` command with `--date` and
  `--backfill-days` options. Backfill script at
  `scripts/backfill_exchange_rates.py` for initial 365-day population.
- **API** -- `?currency=BRL|USD` query parameter on all price endpoints
  (cards, collection, market movers, stats). New exchange rate endpoints:
  `GET /api/v1/exchange-rates/current` and
  `GET /api/v1/exchange-rates/history`.
- **Frontend** -- BRL/USD toggle in sidebar (replaces static BRL indicator),
  persistent via localStorage with cross-tab sync. All price displays
  use `formatCurrency()` with locale-aware formatting (R$ for BRL,
  $ for USD).
- **Architecture decision:** [ADR-0005](docs/adr/0005-multi-currency-read-time-conversion.md)
  documents the read-time conversion approach.

### F19 -- Moeda Pila (Regional Currency) (2026-08-21)

Added "Pila" as a third currency option -- a regional currency used in
Rio Grande do Sul (Brazil), 1:1 with BRL, displayed in extenso format
(e.g., "230 pilas e 21 centavos"):

- **Pila formatter** -- `src/currency/pila_formatter.py` with `format_pila()`
  function using pt-BR thousands separator, singular/plural inflection for
  "pila"/"pilas" and "centavo"/"centavos", centavos omitted when zero.
  Mirrored as `formatPila()` in `frontend/src/utils/format.ts`.
- **Currency enum** -- `PILA` added to `Currency` enum in domain models.
  `CurrencyConverter.convert()` treats PILA as 1:1 with BRL (no exchange
  rate lookup). All API router `?currency=` validators updated to accept
  `BRL|USD|PILA`.
- **Frontend formatter** -- `formatCurrency()` dispatcher routes `PILA` to
  `formatPila()`. `CurrencyCode` type extended to include `"PILA"`.
- **RS flag** -- simplified Rio Grande do Sul state flag SVG at
  `frontend/src/assets/rs-flag.svg`. `CurrencyIndicator` component renders
  the flag for PILA, "R$" for BRL, "$" for USD. Integrated into Dashboard,
  MyCollection, and CollectionCardDetail price displays.
- **CurrencyToggle** -- 3-button toggle (BRL / USD / Pila) with RS flag
  icon on the Pila button. `toggle()` cycles through all three currencies.
- **User preference** -- `preferred_currency` field on `UserRow` and `User`
  models (default "BRL"). `PATCH /api/v1/auth/me/preferences` endpoint
  accepts `{"preferred_currency": "BRL"|"USD"|"PILA"}`. Profile endpoint
  includes `preferred_currency` in response.

### F23 -- Deck Import (2026-08-21)

Added deck management: import deck lists from text or CSV, view deck
contents with visual ownership indicators, and navigate to card detail pages.

- **Database models** -- new `decks` and `deck_cards` tables with indexes
  for user and card lookups
- **Deck parser** -- text format parser supporting `{qty} {name}`,
  `{qty} {name} [{set}]`, `{qty} {name} [{set}:{number}]` with comments
  and blank line handling. CSV parser reuses collection column mapping.
- **Deck importer** -- orchestrates parsing, card linking (set+number
  exact match, then unique name match), and storage
- **Repository methods** -- 9 new methods: create_deck, add_deck_cards,
  get_deck, list_decks, delete_deck, get_deck_cards,
  get_deck_cards_with_ownership (3-tier matching: card_id, set+number,
  name), get_deck_summary, link_deck_card
- **API endpoints** -- `POST /api/v1/decks` (import from text/CSV),
  `GET /api/v1/decks` (list with summaries), `GET /api/v1/decks/{id}`
  (detail with ownership + images + prices), `DELETE /api/v1/decks/{id}`
- **Frontend** -- DeckList page (grid of deck cards with ownership %),
  DeckView page (card grid with darkened overlay for unowned cards),
  DeckImportModal (name, format toggle, content textarea, description),
  DeckCardTile (ownership overlay, quantity badge, navigation to
  collection or card detail)
- **API client** -- `apiPost` and `apiDelete` helpers added to client.ts
  for non-GET requests with auth token support
- **Navigation** -- "My Decks" nav item in sidebar (auth required),
  `/decks` and `/decks/:id` protected routes

### F24 -- Platform Polish & Fixes (2026-08-21)

Batch of bug fixes, UX improvements, and cross-cutting enhancements:

- **Collection card detail fix** -- `apiGet` now sends JWT auth headers
  (matching `apiPost`/`apiDelete`), and the collection detail endpoint
  checks entry ownership (IDOR prevention). Clicking a card in My
  Collection now correctly opens its detail page.
- **Explore Cards images** -- image fallback chain uses `name_en` for
  Scryfall lookups. Cards with Portuguese-only names show clean placeholders.
- **Explore Cards prices** -- `formatPriceOrFallback()` helper shows
  "No price data" (muted text) instead of misleading "R$ 0,00" for
  unpriced cards.
- **Dashboard coverage breakdown** -- new `priced_count` metric shows
  both "linked" and "priced" percentages with explanatory text. Low
  coverage hint suggests syncing with MYP.
- **Interactive price chart** -- Recharts Brush for time range selection,
  click-drag zoom via ReferenceArea, dynamic Y-axis (no more R$100 cap),
  crosshair cursor, and reset zoom button.
- **i18n (EN + PT-BR)** -- react-i18next setup with full string extraction
  across all pages and components. LanguageContext with localStorage
  persistence. LanguageSelector on login page and sidebar.
- **Language preference** -- `preferred_language` column on users table,
  synced via `PATCH /auth/me/preferences`. Language choice persists
  across sessions.
- **Visual redesign** -- dark theme with `tcg-*` design tokens (CSS custom
  properties + Tailwind extend). Glass-morphism cards, vibrant accent
  colors, consistent typography hierarchy, hover effects across all
  components.
- **New API helper** -- `apiPatch()` added to frontend API client.
- **Tests:** 1179 backend (94.87% coverage), 479 frontend (48 files)

### F32 -- Real-time Scan Progress (SSE) (2026-08-21)

Replaced 3-second polling with Server-Sent Events (SSE) for real-time scan
progress streaming. Each card scanned produces an event with its name,
price result, and running totals. The collection grid updates as data
arrives instead of waiting for a full re-fetch at the end.

- **Event bus** -- in-memory pub/sub using `asyncio.Queue` per scan,
  keyed by scan_id. Thread-safe publishing via `call_soon_threadsafe`
  for the background scan thread.
- **ScanEvent model** -- `src/domain/events.py` dataclass with
  `to_sse_json()` serialization (scan_started, card_scanned, scan_complete).
- **SSE endpoint** -- `GET /api/v1/scans/{id}/stream?token=<jwt>` returns
  `text/event-stream`. Auth via query param (EventSource limitation).
  Keepalive comments every 30s. Returns final event for already-completed scans.
- **useScanStream hook** -- wraps EventSource with typed event parsing,
  progress state, and automatic fallback to 3s polling on SSE failure.
- **useCollectionRefresh v2** -- swapped setInterval polling for SSE via
  useScanStream. Public API unchanged (isRefreshing, progress, startRefresh,
  cancelRefresh). New `lastScannedCard` field for per-card details.
- **ScanProgressBar component** -- enhanced progress display with current
  card name, price-found ratio, and estimated time remaining.
- **Live card updates** -- card prices update in the collection grid as
  scan events arrive, with 2-second highlight animation (green for price
  found, amber for no price).
- **Backwards compatible** -- existing polling endpoint still works.
- **i18n** -- 9 new keys in EN and PT-BR for streaming progress UI.

### F37 -- Scheduled Scans (2026-08-21)

Added automated scheduling for collection price scans using APScheduler,
so users can set up recurring scan jobs (e.g., daily at 6am) without
manual intervention:

- **APScheduler 3.x integration** -- `ScanScheduler` service wraps a
  `BackgroundScheduler` with `CronTrigger` jobs. Starts/stops via
  FastAPI lifespan context manager. Controlled by `TCG_SCHEDULER_DISABLED`
  env var for test/CI environments.
- **Domain model** -- `ScheduledScan` dataclass and `ScheduleStatus` enum
  (`active`, `paused`, `disabled`). `ScheduledScanRow` SQLAlchemy model
  with user_id, cron expression, scan type, filters, error tracking.
- **Repository CRUD** -- 8 new methods: create, get, list (with user
  filter + pagination), count, update, delete, get_active_schedules.
  Per-user limit of 10 active schedules enforced at API level.
- **Cron validation** -- `validate_cron()` rejects sub-hour intervals
  (bare `*` or `*/N` where N<60 in minute field). Uses `croniter` for
  expression parsing and next-run calculation.
- **Auto-pause on failure** -- consecutive errors tracked via
  `error_count`. When `error_count >= max_retries`, schedule is
  automatically paused. Successful runs reset the counter.
- **Concurrency guard** -- `threading.Lock` prevents overlapping
  executions of the same schedule.
- **API endpoints** -- 6 endpoints under `/api/v1/schedules`: POST
  (create), GET list, GET detail, PATCH (update/pause/resume), DELETE,
  POST trigger (run now). All require JWT auth.
- **CLI commands** -- `schedule-list` (table display with status filter),
  `schedule-add` (with cron validation), `schedule-remove` (by ID).
- **Frontend** -- Schedules page with full CRUD: ScheduleForm (cron
  presets for Daily 6am, Every 12h, Weekly Monday, Monthly),
  ScheduleTable (status badges, error count, action buttons for
  pause/resume/trigger/edit/delete), loading/error/empty states.
- **i18n** -- 30+ keys in EN and PT-BR for schedule management UI.
- **Tests:** 71 new backend tests, 20 new frontend tests (91 total).

### F42 -- Ban Engine in My Collection (2026-08-22)

Added ban analysis and alerts to the collection experience. When any card
in the user's collection is banned or restricted in a format, the system
highlights it with visual indicators and an alert banner:

- **Repository methods** -- 4 new query methods using single JOIN queries
  (no N+1): `get_banned_collection_cards` (format/status filter),
  `get_collection_ban_summary` (aggregate counts),
  `get_card_legalities_with_history` (per-card with change detection),
  `get_recently_changed_card_ids` (configurable time window)
- **BanAnalyzer service** -- pure functions that enrich repository data
  with `recently_changed` flags, image URLs (Scryfall), and status
  priority sorting (banned > restricted > legal > not_legal)
- **API endpoints** -- `GET /collection/banned` (lists banned/restricted
  cards with `?format=` and `?days=` params), `GET /collection/{id}/legality`
  (per-card legality with change info). Collection summary extended with
  `banned_count` and `recently_changed_count` fields.
- **BanAlertBanner** -- dismissible warning banner on My Collection page.
  Red for banned cards, amber for restricted-only. Session-scoped dismiss
  via `sessionStorage` (reappears on new browser session).
- **BanBadge** -- overlay badge on collection card tiles showing "BANNED"
  or "RESTRICTED" with pulsing ring animation for recently changed items.
  Red ring highlight on affected card tiles.
- **LegalityPanel** -- format legality panel on CollectionCardDetail page.
  Shows all format statuses in a 2x3 grid with expand/collapse (default 8
  shown). "NEW" cyan chip for recently changed legalities with tooltip
  showing old status and change date. Handles loading, empty, and unlinked
  card states.
- **i18n** -- 18 new keys in EN and PT-BR for ban engine UI
- **Tests:** 22 new backend tests, 23 new frontend tests
- **Diagrams** -- architecture and user journey diagrams at
  `docs/diagrams/F42-architecture.mmd` and `docs/diagrams/F42-journey.mmd`

### F46 -- Canonize Robustness (2026-08-22)

Hardened the canonize (link to price tracking) flow:

- **Backend** -- Added `except Exception` clause to the MYP fetch block in
  `POST /collection/{entry_id}/canonize`. MYP failures (timeout, network,
  parse errors) no longer propagate as 500. Card is still linked
  successfully; response includes a `myp_fetch_warning` error detail.
- **Frontend** -- Added `refetch()` on canonize failure/error to keep UI
  in sync. Partial success (data + warning) shows amber message instead
  of green. Three-state message display: green (success), amber (partial),
  red (error).
- **i18n** -- `collection.canonizePartial` key in EN and PT-BR.
- **Tests** -- 6 new backend tests, 3 new frontend tests.

### F49 -- Auto-Canonize Collection (2026-08-22)

Automatic bulk linking of collection cards to MYP price tracking, replacing
one-by-one manual canonization:

- **Bulk canonize service** -- `src/collectors/bulk_canonize.py` finds all
  unlinked entries (card_id IS NULL) and orphans (card_id but no SourceCard),
  then canonizes each via MYP search+match+fetch with asyncio.Semaphore
  concurrency control. Handles NotFoundError, RateLimitError, ServerError
  gracefully. Returns detailed summary (total/canonized/failed/skipped/rate_limited).
- **API endpoint** -- `POST /api/v1/collection/canonize-all` (JWT auth,
  optional `?limit=` param). Returns BulkCanonizeResult.
- **Auto-canonize on import** -- CSV import now tracks new entry IDs and
  schedules background canonization via FastAPI BackgroundTasks. Import
  response includes `canonize_scheduled: bool`.
- **CLI** -- `canonize-all --user-id <id>` with `--limit`, `--concurrency`,
  and `--dry-run` options. Dry-run shows unlinked count without MYP calls.
- **Frontend** -- BulkCanonizeButton on MyCollection page, visible only
  when unlinked cards exist. Amber button with unlinked count, loading
  spinner, result/error banners, auto-refresh on completion.
- **i18n** -- 6 new keys in EN and PT-BR for canonize UI.
- **Tests:** 61 new tests (34 backend + 27 frontend).

### F50 -- Manual Price Entry (2026-08-22)

Manual price input for collection cards, filling the gap for cards without
automatic MYP pricing data:

- **API endpoint** -- `PATCH /api/v1/collection/{entry_id}/price` accepts
  `{price, currency}` body (BRL/USD/PILA). Auth + IDOR check. USD prices
  converted to BRL via PTAX before storage. Auto-creates minimal CardRow
  for unlinked entries.
- **Price storage** -- reuses `PriceObservationRow` with `source="manual"`.
  Manual prices coexist with MYP/jsonld prices in the timeline. Same-day
  upsert (setting price twice updates, not duplicates).
- **Price source indicator** -- `price_source` field on all collection
  responses ("manual", "myp", "jsonld_snapshot", null). Priority: latest
  date wins; manual wins same-day ties.
- **Frontend** -- `ManualPriceInput` component on card detail page (numeric
  input + Save button + validation + success/error feedback).
  `PriceSourceBadge` amber badge for manual prices. Pencil icon on
  collection tiles for manually priced cards.
- **i18n** -- 10 new keys in EN and PT-BR for manual price UI.
- **Tests:** 92 new tests (47 backend + 45 frontend).

### F85 -- Admin Error Tracking & Structured Error Logs (2026-08-28)

Centralized error capture and admin visibility for all application errors:

- **Error capture** -- all unhandled API exceptions and scan/provider errors
  are captured via `ErrorLogger` with pluggable sinks (DB + JSONL). Request
  context (method, path, user, params) and full tracebacks are preserved.
- **Dual storage** -- errors are written to both an `error_log` database table
  (for admin UI queries) and a JSON Lines file (`logs/errors/errors.jsonl`)
  structured for Claude-assisted debugging.
- **Admin panel** -- new "Application Errors" accordion on the admin page
  with level/module/date filters, paginated error list, and detail view
  showing full traceback and request context.
- **CLI** -- `error-cleanup` command with configurable retention
  (`--max-age-days`, `--max-entries`) removes old entries from both DB and
  JSONL. Defaults: 30 days, 10000 entries.
- **Provider resilience** -- scan collectors and provider calls capture
  errors via global logger, so background task failures are visible in the
  admin panel alongside request-triggered errors.

### Database Persistence -- Neon PostgreSQL (ADR-0011)

Production database is **Neon PostgreSQL** (serverless, us-east region).
Data persists between deploys -- no push-db or Litestream needed.

- **`DATABASE_URL`** env var points to the Neon pooled connection string
  (`postgresql://...?sslmode=require`).
- **Local development** can use SQLite (without `.env`) or connect to the
  same Neon instance (with `.env` containing `DATABASE_URL`).
- **Cold start** -- Neon has ~1-2s cold start after 5min idle; SQLAlchemy
  `pool_pre_ping` handles reconnection transparently.
- **Backups** -- managed via Neon dashboard (point-in-time restore).
- **Architecture decision:** [ADR-0011](docs/adr/0011-neon-postgresql.md)
- _(F94 Litestream + R2 replication is superseded and no longer used.)_

### Gap Analysis & UX Hardening (2026-09-02)

Comprehensive review of 21 pages, 78 API endpoints, and 7 user journeys
identified 34 gaps. Five features shipped in a single parallel batch:

- **F95 Onboarding & Empty States** -- Enhanced `EmptyState` component
  (title, description, multiple actions, compact mode). Welcome banner on
  first login (localStorage-gated, 3 step cards, dismissable). Dashboard,
  collection, and deck pages show actionable CTAs in empty states instead
  of bare text. i18n completeness test ensures EN/PT-BR key parity.

- **F96 Credit Transparency** -- Credit cost visible inline on action
  buttons *before* clicking (CostBadge component). CreditConfirmModal
  enhanced with "Claim Bonus" shortcut and "how to earn" guidance when
  balance is insufficient. TreasureBalance shows animated feedback after
  bonus claim. Admin scheduled scan table highlights credit-paused scans
  with red badge and recovery hint.

- **F97 Navigation & Cross-Links** -- Breadcrumbs added to all 11
  secondary pages. Bidirectional links between Market and Trending pages.
  Ownership badge on trending cards (green checkmark if user owns the
  card, via `useOwnedCardIds` hook). "Add to Collection" CTA on card
  detail page for non-owned cards (opens BatchAddModal pre-filled).
  "Add Missing Cards" button on deck view when ownership < 100%.

- **F98 Scan Results & Action Feedback** -- Backend: ScanRun API response
  includes computed `priced_count`, `not_found_count`, `rate_limited_count`
  (parsed from `error_summary` JSON, no DB migration). Frontend:
  `ScanSummaryCard` persists after bulk refresh until dismissed (replaces
  the old 2-second auto-fade). Undo delete toast with 5-second delayed
  execution (survives page navigation via `PendingDeleteProvider` context).
  Inline edit save feedback (emerald checkmark flash).

- **F99 Data Integrity Hardening** -- Foreign key constraints added to 11
  tables. Composite indexes on 4 hot query paths. Orphan cleanup CLI
  command (`cleanup-orphans`). Sync collection pipeline wrapped in atomic
  transaction (rollback on failure). Exchange rate fallback with
  bidirectional 7-day search. N+1 query fix in `link_orphan_source_cards`
  (single correlated UPDATE). 274 new integration tests.

Full gap analysis: [`docs/gap-analysis-2026-09-02.md`](docs/gap-analysis-2026-09-02.md)

### F124 -- Collection Valuation Panel & Liga Link Fix (2026-09-13)

- **Paid-price quick edit** -- `PaidPriceQuickEdit` component lets users set
  the acquisition price inline from the collection grid tile
  (`PATCH /collection/:id`) or from the card detail page
  (`AcquisitionPriceInput`). List and detail responses now return the paid
  price alongside the latest market price.
- **P&L semantics** -- Profit/loss is computed only over priced cards
  (`unpriced_card_count` reported separately so totals aren't silently
  diluted by cards with no market price), and is foil-aware (foil and
  non-foil paid prices tracked independently via
  `liga_id`/`liga_id_foil`).
- **Dashboard investment summary** -- `DashboardInvestmentSummary` adds an
  invested/current-value/P&L KPI block to the Dashboard, fed by
  `GET /collection/portfolio-summary` (same endpoint used by
  `PortfolioDashboard` on the collection page). The old market summary
  strip was removed from `Dashboard.tsx`; `TrendingSection` stays.
- **Liga link fix (ADR 0012)** -- "Ver na LigaMagic" links on card detail
  and collection detail now point at the exact page the price was scraped
  from, not a generic name search. Liga sweep and `refresh-liga` persist
  the fetched page URL via `liga_url_recorder` (validated by
  `src/providers/liga/urls.py`) into the new `liga_card_urls` table; the
  API falls back to a name-based search URL when no stored URL exists yet
  (it fills in on the next sweep, bounded by `max_age_days`).

### F139 -- Guest User Profile (2026-09-18)

Added a guest/demo login and role-based beta access control:

- **User roles** -- new `role` column on `users` table (VARCHAR(20), default
  "admin"). Guest user seeded via `seed-users` CLI with hardcoded demo
  credentials. Role drift auto-correction on re-seed.
- **Beta access gating** -- `BetaRoute` component blocks guest users from
  beta features (decks, achievements, alerts, import). Sidebar items for
  beta sections are visually disabled with a toast message on click.
- **AuthContext** -- `hasBetaAccess` derived from `user.role !== "guest"`.
  Unauthenticated users are not blocked (public beta routes remain open).
- **Architecture decision:** [ADR-0013](docs/adr/0013-guest-user-role-system.md)

### F168 -- Price History Densification (2026-09-21)

Daily price snapshots that fill gaps in price history charts:

- **Snapshot service** -- `src/collectors/price_snapshot.py` reads the latest
  known price for every card and writes a `daily_snapshot` observation to
  `price_observations`. Naturally idempotent via the unique constraint on
  `(source, external_id, observed_at)`.
- **CLI commands:**
  - `daily-snapshot` -- run a single daily snapshot (schedule via Task
    Scheduler or cron for continuous coverage).
  - `backfill-snapshots --days N` -- backfill up to N days (max 90) of
    snapshot history for cards that have prices but no snapshots yet.
- **Admin API** -- `POST /api/v1/admin/jobs/snapshot-prices` triggers a
  snapshot from the admin panel (requires admin auth).
- **Chart integration** -- `GET /cards/{id}/history` and
  `GET /cards/price-trends` now include `daily_snapshot` observations,
  producing denser price charts over time.

### F175 -- Trending Market Mode (2026-09-24)

Fixes `/trending` and the Dashboard ticker when "minha coleção" is
unchecked:

- **Market-mode query** -- `GET /api/v1/market/trending/{gainers,losers}`
  without `collection_only` now includes non-foil Liga sweep prices
  (`liga_{id}`) and manual prices (`manual_{id}`), not just
  `source_cards`, via the new `src/database/trending_queries.py` module.
  Foil series (`liga_{id}_foil`) are excluded so they never mix with
  non-foil prices.
- **Cache fix** -- query errors/timeouts are no longer cached for 30
  minutes; only successful responses are stored (empty results expire
  after 2 minutes), so a retry can succeed right away.
- **Diagnostics** -- `python scripts/diagnose_trending_f175.py` checks
  market-mode query timing against the Neon `statement_timeout`.
- **Docs:** [PRD](docs/prd/F175-trending-market-mode.md),
  [architecture diagram](docs/diagrams/F175-architecture.mmd),
  [user journey diagram](docs/diagrams/F175-journey.mmd).

### F178 -- News Collection via Offline Routine (2026-09-24)

Fixes the News page (F166), which always showed the empty state because
`fetch-news` was broken at import time (`feedparser` was never declared)
and nothing ever populated `news_items`:

- **Fetcher rewrite** -- `src/services/news_fetcher.py` now uses `httpx`
  (already a dependency) and the stdlib `xml.etree.ElementTree` for
  RSS/Atom parsing, removing the undeclared `feedparser` dependency.
  Per-source status is tracked (HTTP status, entry count, error).
- **CLI** -- standalone `python -m src.cli.main fetch-news` command
  (`src/cli/news_cmd.py`), with `--check-sources` (dry run, reports
  source health without writing to the DB), `--source NAME` (restrict to
  named source(s)), and `--max-per-source`. Exits non-zero when every
  source fails. Feed sources can be overridden via the `NEWS_FEED_SOURCES`
  env var (`"Name|url;Name2|url2"`).
- **Offline routine** -- `bats/fetch-news.bat` runs the CLI locally and
  writes straight to Neon via `DATABASE_URL`, matching the pattern of
  `bats/process-queue.bat`. No server-side scraping or scheduler on Render.
- **API** -- `GET /api/v1/news` stays read-only. New
  `GET /api/v1/news/status` returns `{total_items, last_fetched_at,
  newest_published_at}` so the UI can show data freshness.
- **Frontend** -- `NewsPage` distinguishes an empty database, an empty
  filtered result, and a fetch error, plus a "desatualizado" hint when the
  status endpoint reports stale data.
- **Architecture decision:** [ADR-0019](docs/adr/0019-news-collection-offline-bat.md)

### F171 -- Import respecting the file currency (2026-09-24)

Fixes CSV/purchase/batch imports storing a USD export as if it were BRL.
`user_collection.acquisition_price` is always BRL; a foreign amount is now
converted once, at the import boundary, instead of being stored as-is:

- **CSV import** -- `POST /api/v1/collection/import` accepts
  `?currency=auto|BRL|USD` (default `auto`) and `?dry_run=true` (detect only,
  no writes). `ImportResult` adds `detected_currency`, `currency_source`,
  `currency_confidence`, `currency_evidence`, `priced`, `converted`,
  `exchange_rate`, `price_warnings`, `dry_run`. Detection also recognizes
  ManaBox/generic export headers (`Price`, `Purchase price`, `Preço`,
  `Valor`), not just the Liga Magic column set.
- **`CsvImportModal`** -- runs the dry run first, shows the detected
  currency/confidence with a low-confidence warning, and offers an
  Auto / BRL / USD selector before the real import.
- **Purchase HTML import** -- USD order items are converted to BRL using the
  order-date PTAX rate; the preview shows a `US$ x → R$ y` badge
  (`data-testid="purchase-converted-badge"`) with the rate, and an item that
  cannot be converted (no rate) is listed unmatched with reason
  `currency_conversion_failed` instead of being stored with a wrong price.
- **Batch text entry** -- an optional price token (`R$12,50`, `US$3.10`,
  `$3.10`) is parsed and stored as a BRL `acquisition_price`.
- **CLI** -- `import-csv --currency auto|BRL|USD`; `--dry-run` prints
  `Currency`, `Source`, `Confidence`, `Priced rows`; the real import prints
  `Priced`, `Converted USD->BRL`, `Rate`, and up to 5 price warnings.
- **Bug fix** -- `parse_brl_price("12.50")` no longer returns `1250`
  (dot-decimal amounts without a thousands separator are parsed correctly).
- **Architecture decision:** [ADR-0014](docs/adr/0014-import-currency-normalization.md)
- **Docs:** [PRD](docs/prd/F171-collection-import-currency.md),
  [architecture diagram](docs/diagrams/F171-architecture.mmd),
  [user journey diagram](docs/diagrams/F171-journey.mmd).

### F176 -- Collection Price History (definitive fix) (2026-09-24)

- **Root cause:** writers (Liga sweep, catalog seeder, MYP, manual entry,
  daily snapshot) and readers (`/collection/{id}/history`,
  `/collection/{id}/metrics`) disagreed on the `source`/`external_id` key
  contract, so most collection cards showed only 1-2 chart points or none.
- **Architecture decision:** [ADR-0017](docs/adr/0017-collection-price-history-keys.md).
- **Endpoints changed:** `/collection/{id}/history`, `/collection/{id}/metrics`,
  and `/cards/{id}/history` (now return a `meta` block plus a `source` per
  point).
- **Snapshot behavior:** `liga-sweep` now runs a daily snapshot automatically
  at the end of the sweep, so per-card history keeps growing without a
  separate scheduled job.
- **Backfill:** `backfill-snapshots --days N` forward-fills gaps with the
  latest real observation (carry-forward, capped at 30 days); `--dry-run`
  only counts what would be inserted.
- **`.bat`:** `bats/daily-snapshot.bat` is a manual/backfill fallback for
  Windows Task Scheduler -- it is not the primary mechanism, since the
  post-sweep snapshot already covers the daily case.
- **UI:** collection and card price charts render the backfilled/forward-fill
  points alongside real observations.
- **Operational recommendation:** after deploying, run
  `python -m src.cli.main backfill-snapshots --days 90 --dry-run` once to
  preview, then re-run without `--dry-run` to write (against the Neon
  database configured via `.env`).

### F179 -- Achievement Treasure Rewards (2026-09-24)

Achievements (F109) now credit Treasure tokens the first time each one
unlocks, instead of giving nothing back:

- **Reward tiers:** 50 / 100 / 250 / 500 / 1000 Treasure, one tier per
  achievement based on difficulty. Crediting is idempotent -- exactly one
  ledger row per (user, achievement), safe against duplicate/concurrent
  `/check` calls.
- **Backfill:** achievements unlocked before this feature are credited
  lazily on the next `/api/v1/achievements/check` call for that user, or in
  bulk via `python -m src.cli.main backfill-achievement-rewards
  [--dry-run] [--user-id N]`.
- **API:** `GET /api/v1/achievements` now returns `reward`, `tier`, and
  `reward_credited` per achievement; `POST /api/v1/achievements/check`
  returns the rewards credited in that call plus the updated Treasure
  balance.
- **Frontend:** `AchievementsPage` shows the reward per card and an
  earned/total Treasure summary; the unlock toast shows "+N Tesouros" and
  refreshes the Treasure balance. The achievement toast notifier is now
  mounted app-wide (`AchievementNotifierHost` in `Layout.tsx`) instead of
  being unreachable.
- **Bug fix:** the `treasure_hunter` achievement checked for
  `reason == "bonus"`, but `CreditService.claim_bonus` writes
  `reason="bonus_claim"`, so it could never unlock. It now checks for
  `bonus_claim` and is reachable.

### F177 -- Ban List (2026-09-24)

Fixes the banlist sync (JSONL/gzip download, redirect-following, and
set-code mapping were all broken) and rebuilds the ban list page around a
compact, owned-aware view with per-card history:

- **Sync fix** -- `src/collectors/banlist_sync.py` prefers Scryfall's
  `jsonl_download_uri` bulk data (falls back to the JSON array), streams it
  with `httpx.AsyncClient(follow_redirects=True)`, and maps set codes via
  `map_to_scryfall_set_code` before indexing. Storage is compact
  (diff-only, baseline policy) and writes are batched
  (`bulk_upsert_legalities` / `bulk_insert_legality_changes`, chunked
  `ON CONFLICT`). The sync now fails loudly (non-zero exit / raised error)
  instead of silently no-op'ing when 0 lines or 0 matches are found.
- **`.bat`** -- `bats/banlist-sync.bat` runs
  `python -m src.cli.main banlist-sync` locally (writes straight to Neon via
  `.env`, like `liga-sweep`); suggested Windows Task Scheduler cadence is
  daily at 06:00. Production can also be refreshed via
  `POST /api/v1/banlist/sync` (auth required).
- **API** -- `GET /api/v1/banlist` accepts `?owned_only=true` (auth) to
  restrict results to cards in the caller's collection; entries are grouped
  by format. New `GET /api/v1/banlist/status` reports sync freshness
  (`legalities_count`, last sync timestamp) so the UI can show an
  empty/not-synced state.
- **Frontend** -- `BanList.tsx` renders the grouped list with the "Somente
  minha coleção" toggle; clicking a card opens `BanCardDetailModal.tsx`,
  which shows current legalities plus the full ban/unban history timeline
  for that card.
- **Routing** -- the standalone "Ban History" nav item and `BanHistory.tsx`
  page were removed; `/banlist/history` now redirects to `/banlist`
  (history is reached per-card from the modal instead).

### F174 -- Trade Pages Adopt the Collection Filter Bar (2026-09-24)

Trades (Marketplace, My Trades, Trade Matches) now use the same filter bar and
grid as My Collection: search, set icons, sort, grid size, and status chips.

- **New endpoints:** `GET /api/v1/marketplace/listings/sets` and
  `GET /api/v1/trade/duplicates/sets` (set facets).
- **Extended:** `GET /api/v1/marketplace/listings?sort_by=name|set|number|price&sort_dir=asc|desc`
  and `GET /api/v1/trade/duplicates?search&set_code&sort_by=quantity|name|set|number|price&sort_dir=asc|desc`.

### F172 -- Montar Deck: fix busca de comandante + Sugestão de deck (2026-09-24)

The "Montar Deck" page now works end to end and offers a second mode where
Claude builds a deck from the user's own collection:

- **Commander search fix** -- `GET /api/v1/decks/commanders` matches
  Portuguese names (`name_pt`), dedupes printings, and treats legality as a
  soft filter (cards without legality data are no longer dropped).
  `POST /api/v1/decks/generate` uses real budget prices.
- **Mode chooser** -- `/decks/build?mode=` picks between the manual wizard
  (`mode=manual`) and the new suggestion panel (`mode=suggestion`).
- **Suggestion queue** -- 5 new endpoints under `/api/v1/deck-suggestions`
  (create, list, detail, save-as-deck, delete pending) backed by the new
  `deck_suggestion_requests` table (created from its own module, `checkfirst`).
- **Daily routine** -- `python -m src.cli.main process-deck-suggestions`
  (`--limit`, `--provider cli|api`, `--dry-run`) and
  `bats/deck-suggestions.bat` (Task Scheduler, daily ~03:00). It prompts
  Claude with the user's owned cards, parses the JSON deck, and prices it.
- **Env vars** -- `DECK_SUGGEST_PROVIDER`, `DECK_SUGGEST_CLAUDE_BIN`,
  `DECK_SUGGEST_MODEL`, `DECK_SUGGEST_TIMEOUT`, and `ANTHROPIC_API_KEY`
  (only for `DECK_SUGGEST_PROVIDER=api`, `.env` only). See `.env.example`.
- **Decision:** the default provider is the local `claude -p` CLI (uses the
  operator's Claude login, no key on Render). The opt-in API runner uses
  `httpx`, so there is no `anthropic` SDK dependency.
  [ADR-0015](docs/adr/0015-deck-suggestion-queue-claude.md)

### F173 -- Top Decks do mercado (Metagame) (2026-09-24)

The Top Decks page gains a **Mercado** tab with the top metagame decks per
format (Commander, Standard, Pioneer, Modern, Legacy, Pauper, Vintage), priced
in BRL with our own price data and showing how much of each deck you own.

- **Endpoints** -- `GET /api/v1/meta-decks/formats`,
  `GET /api/v1/meta-decks?format=<fmt>` (`snapshot_date`, `limit`, `offset`)
  and `GET /api/v1/meta-decks/{id}` (decklist + owned quantities). Anonymous
  users get values without `owned_pct`.
- **Collection** -- `python -m src.cli.main collect-metagame [-f modern]
  [--limit 20] [--dry-run] [--no-cache]` fetches decks politely (rate limit +
  on-disk HTTP cache in `data/cache/`, gitignored) and resolves cards against
  our catalog. Runs only locally via `bats/collect-metagame.bat` (weekly,
  Task Scheduler), writing straight to Neon -- never from Render.
- **Sources** -- EDHREC for Commander, MTGTop8 for the constructed formats.
  [ADR-0016](docs/adr/0016-metagame-deck-sources.md)
- **UI** -- `/decks/ranking?view=meta` (tabs "Meus decks" / "Mercado", format
  pills, expandable decklists, "load more"); the Market page Top Decks preview
  links to it via "Ver metagame".
- **Docs:** [PRD](docs/prd/F173-metagame-top-decks.md),
  [architecture diagram](docs/diagrams/F173-architecture.mmd),
  [user journey diagram](docs/diagrams/F173-journey.mmd).

### F180 -- Reality Fracture Catalog (2026-09-28)

Added Reality Fracture (FRA) and FRC Commander sets to the card catalog via
Scryfall bulk seed. New `bats/catalog-seed-fra.bat` script seeds the Scryfall
catalog and scans FRA + FRC prices via Liga Magic in one step. Token sets
(TFRA, TFRC) are seeded but not scanned (Liga does not list tokens).

- **Usage:** run `bats\catalog-seed-fra.bat` after Scryfall publishes FRA
  bulk data (expected 2026-09-28 to 2026-10-02). After completion, FRA cards
  appear on the `/cards` page with the set filter.
- **No code changes** -- uses existing catalog infrastructure (`catalog seed`,
  `catalog scan`).
- **Docs:** [PRD](docs/prd/F180-reality-fracture-catalog.md),
  [architecture diagram](docs/diagrams/F180-architecture.mmd),
  [user journey diagram](docs/diagrams/F180-journey.mmd).

## Deployment

TEDHC Market deploys as a single web service on [Render](https://render.com).

**Quick deploy:**
1. Fork/connect this repo on Render
2. Create a new Web Service → select Docker runtime
3. Use the `render.yaml` Blueprint for auto-configuration
4. Set `TCG_CORS_ORIGINS` to your Render URL after first deploy
5. Set `DATABASE_URL` to your Neon PostgreSQL pooled connection string

**Environment variables:** see `.env.example` for the full reference.

**Gitflow:** development on `homol` branch, production deploys from `main`.

### F183 -- Card Detail Page: Prominent Ban/Legality Section

- **BannedFormatsSummary alert box**: red (banned) or yellow (restricted-only)
  alert at the top of the card detail page listing affected formats with
  LegalityBadge chips. Hidden when the card is legal in all formats.
- **LegalityPanel repositioned**: moved from below the two-column grid into the
  right column after MetricsPanel, visible without scrolling.
- **Ban history grouped by format**: events now grouped under format
  sub-headings for easier scanning.
- i18n keys added for en and pt-BR.

## Roadmap

- **Social & Trade Matching (F110):** wishlist, duplicates, trade matcher
- **Admin Console Operations (F100):** trigger jobs from admin, DB backup, audit log
- **Marketplace Completion (F101):** share code detail page, copy code, nav link
- **Additional Sources:** CardMarket, TCGPlayer (international pricing)
- **Price Fallback Sources (F21):** deferred
