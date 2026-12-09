#!/usr/bin/env bash
# Start the all-in-one ShipShape image: PostgreSQL, migrations, API, nginx.
set -euo pipefail

export APP_ENV="${APP_ENV:-development}"
export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://shipshape:shipshape@127.0.0.1:5432/shipshape}"
export PROJECT_STORAGE_ROOT="${PROJECT_STORAGE_ROOT:-/data/projects}"
export WORKSPACE_ROOT="${WORKSPACE_ROOT:-/data/workspaces}"
export AUTH_SECRET_KEY="${AUTH_SECRET_KEY:-$(openssl rand -hex 32)}"

POSTGRES_USER="${POSTGRES_USER:-shipshape}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-shipshape}"
POSTGRES_DB="${POSTGRES_DB:-shipshape}"

mkdir -p "$PROJECT_STORAGE_ROOT" "$WORKSPACE_ROOT" /var/lib/postgresql /var/run/postgresql

echo "[allinone] starting PostgreSQL"
service postgresql start
for _ in $(seq 1 30); do
  pg_isready -h 127.0.0.1 -p 5432 >/dev/null 2>&1 && break
  sleep 1
done
pg_isready -h 127.0.0.1 -p 5432

if ! su postgres -c "psql -tAc \"SELECT 1 FROM pg_roles WHERE rolname='${POSTGRES_USER}'\"" | grep -q 1; then
  su postgres -c "psql -c \"CREATE ROLE ${POSTGRES_USER} LOGIN PASSWORD '${POSTGRES_PASSWORD}'\""
else
  su postgres -c "psql -c \"ALTER ROLE ${POSTGRES_USER} WITH LOGIN PASSWORD '${POSTGRES_PASSWORD}'\""
fi
if ! su postgres -c "psql -tAc \"SELECT 1 FROM pg_database WHERE datname='${POSTGRES_DB}'\"" | grep -q 1; then
  su postgres -c "createdb -O ${POSTGRES_USER} ${POSTGRES_DB}"
fi

echo "[allinone] applying migrations"
cd /opt/shipshape/backend
alembic upgrade head

if [ -n "${SHIPSHAPE_EMAIL:-}" ] && [ -n "${SHIPSHAPE_PASSWORD:-}" ]; then
  echo "[allinone] ensuring preview account ${SHIPSHAPE_EMAIL}"
  SHIPSHAPE_PASSWORD="$SHIPSHAPE_PASSWORD" \
    python -m app.cli create-user --email "$SHIPSHAPE_EMAIL" --claim-unowned
fi

echo "[allinone] starting API on 127.0.0.1:8000"
python -m uvicorn app.main:app \
  --host 127.0.0.1 \
  --port 8000 \
  --no-access-log \
  --proxy-headers \
  --forwarded-allow-ips "*" \
  > /tmp/shipshape-api.log 2>&1 &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT

for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/health/live >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "[allinone] starting nginx on 8686"
exec nginx -g 'daemon off;'
