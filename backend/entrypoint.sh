#!/bin/sh
# Container entrypoint: apply migrations once, then exec the API process.
set -eu

echo "[entrypoint] applying database migrations"
alembic upgrade head

echo "[entrypoint] starting uvicorn on port ${PORT:-8000}"
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --no-access-log \
  --proxy-headers \
  --forwarded-allow-ips "*"
