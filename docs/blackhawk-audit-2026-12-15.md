# BlackHawk Audit Report — 2026-12-15

Full project review across 4 dimensions: Backend, Frontend, Docs/Config, Test Health.
Cards ordered by priority (P0 > P1 > P2 > P3), ready for proactive execution.

---

## P0 — CRITICAL (block next deploy)

### BH-001: render.yaml region mismatch with Neon
- **Category:** infra
- **Files:** `render.yaml:6`
- **Issue:** `region: oregon` but Neon DB is in `us-east`. Latency + connection failures.
- **Fix:** Change to `region: ohio` or whichever matches Neon region. Verify Neon dashboard.

### BH-002: render.yaml still references SQLite + Litestream
- **Category:** infra
- **Files:** `render.yaml:18,27-35`, `render-start.sh:5-14`
- **Issue:** `TCG_DATABASE_URL=sqlite:///...` and Litestream env vars are stale. New deploys without explicit Neon URL revert to SQLite = data loss.
- **Fix:** Remove SQLite default, remove Litestream vars, set `DATABASE_URL` as required env var.

---

## P1 — HIGH (fix this sprint)

### BH-003: Bare except clauses swallow errors silently
- **Category:** backend/error-handling
- **Files:** `src/api/routers/db_sync.py:~97`, `src/api/routers/scans.py:136`
- **Issue:** `except Exception: pass` and `except JWTError: pass` with zero logging.
- **Fix:** Add `structlog.get_logger().warning(...)` at minimum.

### BH-004: Unbounded query loads entire collection into memory
- **Category:** backend/perf
- **Files:** `src/database/repository.py:1725-1733`
- **Issue:** `get_all_collection_entries()` does `.all()` with no LIMIT. OOM risk on large DBs.
- **Fix:** Add pagination or streaming iterator. Document as CLI-only with batch size.

### BH-005: Inconsistent error response patterns
- **Category:** backend/api
- **Files:** `src/api/routers/wishlist.py:118,128,146`, `src/api/routers/collection.py`, `src/api/routers/purchases.py`
- **Issue:** Some endpoints use bare `HTTPException`, others use `api_error()`. Breaks error envelope contract.
- **Fix:** Migrate all to `api_error()` pattern.

### BH-006: Marketplace endpoints return dict instead of ApiResponse
- **Category:** backend/api
- **Files:** `src/api/routers/marketplace.py:71,112,150,190`
- **Issue:** Returns `{"listings": ...}` instead of `success_response()` envelope.
- **Fix:** Wrap all returns in `success_response()`.

### BH-007: Litestream CLI commands still present (deprecated)
- **Category:** backend/dead-code
- **Files:** `src/cli/main.py:1702-1795`
- **Issue:** `backup-r2` and `restore-r2` commands reference Litestream (superseded by Neon).
- **Fix:** Remove or move to `deprecated` command group with warning.

### BH-008: No CI pipeline for tests/lint
- **Category:** infra/ci
- **Files:** `.github/workflows/` (only `daily-scan.yml`)
- **Issue:** No pytest, ruff, or frontend build validation on PR/commit. 5155 tests exist but never run in CI.
- **Fix:** Add workflow: pytest + ruff + `cd frontend && npm run build`.

### BH-009: Coverage threshold non-functional
- **Category:** test/infra
- **Files:** `pyproject.toml:73`
- **Issue:** `--cov-fail-under=70` configured but actual coverage is 29%. Gate is bypassed or not enforced.
- **Fix:** Either lower threshold to realistic target (50%) and enforce, or create incremental coverage plan.

### BH-010: 3 API routers with ZERO tests
- **Category:** test/coverage
- **Files:** `src/api/routers/db_sync.py`, `src/api/routers/price_ingest.py`, `src/api/routers/schedules.py`
- **Issue:** Critical endpoints (DB sync, price ingest, schedules) have no tests at all.
- **Fix:** Add integration tests for each router.

### BH-011: Playwright in CI workflow but unused in code
- **Category:** infra/deps
- **Files:** `.github/workflows/daily-scan.yml:34`
- **Issue:** Installs Playwright + Chromium (~150MB) but all Liga scraping uses curl_cffi.
- **Fix:** Remove Playwright install from workflow.

---

## P2 — MEDIUM (next sprint)

### BH-012: Hardcoded "R$" currency in 11+ frontend files
- **Category:** frontend/i18n
- **Files:** `AlertsPage.tsx`, `CatalogPage.tsx`, `DeckList.tsx`, `DeckView.tsx`, `Evaluations.tsx`, `ImportPurchasesPage.tsx`, `WishlistPage.tsx`, `AlertBell.tsx`, `ArbitrageBadge.tsx`, `AdminPriceRequestsSection.tsx`, `TopDecksPage.tsx`
- **Issue:** Hardcoded "R$" ignores `useCurrency()` context. Users with USD preference see mixed symbols.
- **Fix:** Replace all with `formatCurrency()` from CurrencyContext.

### BH-013: 7 unhandled promises in frontend
- **Category:** frontend/error-handling
- **Files:** `Settings.tsx:29`, `BanList.tsx:114`, `DeckView.tsx:60`, `AddToWishlistButton.tsx:25`, `AdminErrorsSection.tsx:35`, `DashboardTrendingMovers.tsx:44`, `PortfolioDashboard.tsx`
- **Issue:** `.then()` without `.catch()` = silent failures on network errors.
- **Fix:** Add `.catch()` handlers or convert to async/await with try-catch.

### BH-014: Zero React.memo across 115+ components
- **Category:** frontend/perf
- **Files:** All components in `frontend/src/components/`
- **Issue:** No memoization. Heavy components (CardTile, PortfolioDashboard, MyCollection) re-render unnecessarily.
- **Fix:** Add `React.memo` to top 10 most expensive components (CardTile, CardPreviewModal, PortfolioDashboard, CollectionMovers, FilterChips).

### BH-015: Wishlist in-memory filtering
- **Category:** backend/perf
- **Files:** `src/api/routers/wishlist.py:36-47`
- **Issue:** Fetches 1000 items then filters in Python for `acquired=true`. Pagination broken.
- **Fix:** Move filter to SQL query.

### BH-016: README.md references Litestream, not Neon
- **Category:** docs
- **Files:** `README.md:~93`
- **Issue:** Still mentions Litestream restore and ADR-0010. No mention of Neon setup.
- **Fix:** Update with Neon PostgreSQL setup, local vs production DB distinction.

### BH-017: Dockerfile uses Python 3.12, project uses 3.14
- **Category:** infra
- **Files:** `Dockerfile:16`
- **Issue:** Version drift between local dev (3.14), CI (3.14), and Docker (3.12).
- **Fix:** Update to `python:3.14-slim`.

### BH-018: Missing .env.example completeness
- **Category:** config
- **Files:** `.env.example`
- **Issue:** Only 11 lines. Missing: `DATABASE_URL`, `TCG_API_KEY`, `TCG_JWT_SECRET`, `TCG_CORS_ORIGINS`, `TCG_ENV`.
- **Fix:** Add all env vars with descriptions.

### BH-019: SQLAlchemy version constraint too tight
- **Category:** backend/deps
- **Files:** `pyproject.toml:26`
- **Issue:** `sqlalchemy>=2.0,<2.1` blocks minor updates.
- **Fix:** Widen to `>=2.0,<3`.

### BH-020: python-jose no upper bound
- **Category:** backend/deps
- **Files:** `pyproject.toml:36`
- **Issue:** `python-jose[cryptography]>=3.3` — no cap, breaking changes possible.
- **Fix:** Pin to `>=3.3,<4`.

### BH-021: Low coverage services (< 25%)
- **Category:** test/coverage
- **Files:** `news_fetcher.py` (19%), `market_data.py` (18%), `myp/provider.py` (23%), `trending.py` (20%), `purchase_matcher.py` (22%), `achievements.py` (21%), `marketplace/service.py` (17%)
- **Issue:** Critical business logic with minimal test coverage.
- **Fix:** Add targeted unit tests for each, prioritizing error paths.

### BH-022: Unused test fixtures in marketplace/conftest.py
- **Category:** test/dead-code
- **Files:** `tests/marketplace/conftest.py`
- **Issue:** `create_db_user()`, `create_collection_entry()`, `make_client_for_user()` — zero usages.
- **Fix:** Remove or wire up.

### BH-023: Hardcoded seed password in source
- **Category:** backend/security
- **Files:** `src/cli/main.py` (seed_users command)
- **Issue:** `password = os.environ.get("TCG_SEED_PASSWORD", "mudar@123")` — demo password in source.
- **Fix:** Remove default, require env var, or add startup warning.

### BH-024: CORS origins not validated
- **Category:** backend/security
- **Files:** `src/api/app.py:271`
- **Issue:** `TCG_CORS_ORIGINS` from env, no HTTPS enforcement in production.
- **Fix:** Add validation for HTTPS origins when `TCG_ENV=production`.

### BH-025: FK constraint init not wrapped in transaction
- **Category:** backend/db
- **Files:** `src/database/repository.py:76-98`
- **Issue:** `_ensure_columns()` and `_ensure_fk_constraints()` run on init without transaction wrapping.
- **Fix:** Wrap in explicit transaction.

---

## P3 — LOW (backlog)

### BH-026: 158 features without PRDs
- **Category:** docs
- **Issue:** 193 feature folders, only 34 have PRDs. CLAUDE.md requires PRD per feature.
- **Fix:** Batch-generate retrospective PRDs for key features, or accept debt for pre-F95 features.

### BH-027: 70%+ features missing Mermaid diagrams
- **Category:** docs
- **Issue:** CLAUDE.md requires 2 diagrams per feature. Only 51 pairs exist.
- **Fix:** Prioritize diagrams for active/complex features only.

### BH-028: No CHANGELOG.md
- **Category:** docs
- **Fix:** Generate from git log, maintain going forward.

### BH-029: Missing ADRs for F105+ decisions
- **Category:** docs
- **Issue:** Last ADR is 0020. F105-F213 decisions undocumented.
- **Fix:** Add ADRs for major architectural changes (alerts system, PWA, gamification).

### BH-030: CatalogPage dead code
- **Category:** frontend/dead-code
- **Files:** `frontend/src/pages/CatalogPage.tsx`
- **Issue:** Removed from nav (F153) but code remains in bundle.
- **Fix:** Delete or lazy-load behind feature flag.

### BH-031: Frontend test coverage — 71 components + 18 pages untested
- **Category:** test/coverage
- **Issue:** Large test gap in frontend components and pages.
- **Fix:** Prioritize tests for hooks used in multiple pages + critical user flows.

### BH-032: Z-index stacking inconsistency
- **Category:** frontend/css
- **Issue:** Multiple modals use `z-[9999]`, potential conflicts.
- **Fix:** Create z-index scale (z-modal=50, z-overlay=60, z-toast=70).

### BH-033: Missing keyboard navigation on dropdowns
- **Category:** frontend/a11y
- **Issue:** AlertBell and other dropdowns lack arrow key support.
- **Fix:** Add useKeyboardNavigation hook or use Headless UI.

### BH-034: No `engines` field in package.json
- **Category:** frontend/config
- **Fix:** Add `"engines": { "node": ">=20" }`.

### BH-035: didio session_guard disabled
- **Category:** config
- **Files:** `didio.config.json:109`
- **Issue:** Agent runs won't pause on token limit approach.
- **Fix:** Enable with reasonable threshold.

---

## EXECUTION PLAN

### Wave 0 — Infra/Config (P0, no code logic changes)
| Card | Task | Est |
|------|------|-----|
| BH-001 | Fix render.yaml region | 5min |
| BH-002 | Remove SQLite/Litestream from render.yaml + render-start.sh | 15min |

### Wave 1 — Backend Hardening (P1)
| Card | Task | Est |
|------|------|-----|
| BH-003 | Add logging to bare except clauses | 10min |
| BH-004 | Add pagination to get_all_collection_entries | 15min |
| BH-005 | Standardize error responses to api_error() | 20min |
| BH-006 | Wrap marketplace returns in success_response() | 15min |
| BH-007 | Remove Litestream CLI commands | 10min |
| BH-011 | Remove Playwright from CI workflow | 5min |

### Wave 2 — CI + Test Foundation (P1)
| Card | Task | Est |
|------|------|-----|
| BH-008 | Add CI pipeline (pytest + ruff + frontend build) | 30min |
| BH-009 | Fix coverage threshold (lower to 50%, enforce) | 10min |
| BH-010 | Add tests for db_sync, price_ingest, schedules routers | 45min |

### Wave 3 — Frontend Quality (P2)
| Card | Task | Est |
|------|------|-----|
| BH-012 | Replace hardcoded R$ with formatCurrency() | 30min |
| BH-013 | Add .catch() to 7 unhandled promises | 15min |
| BH-014 | Add React.memo to top 5 expensive components | 20min |

### Wave 4 — Backend Quality (P2)
| Card | Task | Est |
|------|------|-----|
| BH-015 | Move wishlist filter to SQL | 15min |
| BH-019 | Widen SQLAlchemy version constraint | 5min |
| BH-020 | Pin python-jose upper bound | 5min |
| BH-023 | Remove hardcoded seed password default | 5min |
| BH-024 | Add CORS origin validation for production | 10min |
| BH-025 | Wrap FK init in transaction | 10min |

### Wave 5 — Docs + Config (P2)
| Card | Task | Est |
|------|------|-----|
| BH-016 | Update README.md (Neon, remove Litestream refs) | 20min |
| BH-017 | Update Dockerfile to Python 3.14 | 5min |
| BH-018 | Complete .env.example | 10min |
| BH-022 | Remove unused test fixtures | 5min |

### Wave 6 — Test Coverage Push (P2)
| Card | Task | Est |
|------|------|-----|
| BH-021 | Add tests for 7 low-coverage services | 60min |

### Wave 7 — Backlog (P3, as time permits)
| Card | Task |
|------|------|
| BH-026–029 | Documentation debt |
| BH-030–035 | Frontend cleanup + a11y |

---

## TOTALS

| Priority | Count | Status |
|----------|-------|--------|
| P0 | 2 | DONE (W0 — 73c23f5) |
| P1 | 9 | DONE (W1+W5 — 73c23f5, f8b677f) |
| P2 | 14 | 12 DONE (W2-W4), 2 PENDING (BH-008, BH-009) |
| P3 | 10 | PENDING |
| **TOTAL** | **35** | 23 DONE, 2 IN-PROGRESS, 10 PENDING |

## EXECUTION LOG

| Commit | Wave | Cards | Tests |
|--------|------|-------|-------|
| 73c23f5 | W0+W1 | BH-001–007, BH-011 | 5115 passed |
| 4071cc8 | W2+W3 | BH-012–015, BH-019–020, BH-023–025 | ruff+tsc clean |
| f8b677f | W4+W5 | BH-010, BH-016–018, BH-022 | 39 new tests |
