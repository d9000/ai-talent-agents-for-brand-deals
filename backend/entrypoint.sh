#!/bin/sh
set -eu

cd /app/backend

if [ "${RUN_MIGRATIONS_ON_STARTUP:-true}" = "true" ]; then
    .venv/bin/alembic upgrade head
fi

exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
