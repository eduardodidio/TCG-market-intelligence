#!/usr/bin/env bash
# Render entrypoint: start the application.
# Persistence is handled by Neon PostgreSQL — no Litestream needed.
set -e

echo "==> Starting application..."
exec sh /app/render-start-app.sh
