#!/usr/bin/env bash
# Local demo bootstrap. Requires Docker Compose v2; secrets stay outside Git.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
command -v docker >/dev/null || { echo '请先安装并启动 Docker Desktop / Docker Engine。' >&2; exit 1; }
docker compose version >/dev/null
if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
fi
DEMO_EMAIL="${DEMO_EMAIL:-owner@example.com}"
if [[ -z "${SHIPSHAPE_PASSWORD:-}" ]]; then
  if [[ ! -t 0 ]]; then
    echo '非交互运行请设置 SHIPSHAPE_PASSWORD；可用 DEMO_EMAIL 指定账号。' >&2
    exit 1
  fi
  read -r -s -p '为演示账号输入密码（至少 10 位）: ' SHIPSHAPE_PASSWORD
  echo
fi
if [[ ${#SHIPSHAPE_PASSWORD} -lt 10 || ${#SHIPSHAPE_PASSWORD} -gt 200 ]]; then
  echo '密码需要 10–200 位。' >&2
  exit 1
fi
export SHIPSHAPE_PASSWORD
docker compose up -d --build --wait --wait-timeout 180
docker compose exec -T -e SHIPSHAPE_PASSWORD backend \
  python -m app.cli create-user --email "$DEMO_EMAIL"
unset SHIPSHAPE_PASSWORD
# `compose port` honors .env and shell port overrides without sourcing .env.
DEMO_ADDRESS="$(docker compose port frontend 8080)"
echo "启动完成：http://${DEMO_ADDRESS}/login，账号：${DEMO_EMAIL}"
echo '已有账号不会重置密码，请使用原密码。演示流程见 docs/DEMO.md。'
