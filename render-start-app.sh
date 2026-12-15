#!/usr/bin/env bash
# Application startup (called directly or via Litestream -exec)
set -e

# Seed admin user (best-effort, fast)
echo "==> Seeding users..."
python -m src.cli.main seed-users || echo "Warning: user seeding failed. Continuing..."

# Seed exchange rates in background so the app starts immediately
# (Render health check has a timeout — we can't block on external APIs)
echo "==> Seeding exchange rates (background)..."
(python -m src.cli.main update-exchange-rate --backfill-days 7 && echo "==> Exchange rate seeding done." || echo "Warning: exchange rate seeding failed.") &

# Start API server
echo "==> Starting TEDHC Market API on port ${PORT:-8000}..."
exec uvicorn src.api.app:create_app --factory --host 0.0.0.0 --port "${PORT:-8000}"
