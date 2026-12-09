# ShipShape AI — Fork Quickstart

This repository is ready to run locally with Docker Compose. Real credentials
(the `.env` file, DeepSeek/OpenAI keys, PostgreSQL data and uploaded projects)
are intentionally **not** committed. Every fork creates its own local data.

## Prerequisites

- Docker 24+ with Compose v2
- Or: Python 3.11+, Node 20+, PostgreSQL 16+ for manual development

## 1. Configure

```bash
git clone <your-fork-url> shipshape-ai
cd shipshape-ai
cp .env.example .env
chmod 600 .env
```

To enable AI, edit `.env`:

```env
LLM_PROVIDER=deepseek
LLM_MODEL=deepseek-chat
LLM_API_KEY=your-own-key
```

AI is optional. Without a key, deterministic Bandit/Ruff scanning still works
and AI status is explicitly `disabled`.

For production, replace `AUTH_SECRET_KEY`:

```bash
openssl rand -hex 32
```

## 2. Start with Docker Compose

```bash
docker compose up -d --build
docker compose ps
```

Open:

```text
http://localhost:8080/login
```

There is no public registration. Create the first account:

```bash
docker compose exec backend python -m app.cli create-user \
  --email owner@example.com --claim-unowned
```

If the command asks for a password, enter a password of at least 10
characters. Or:

```bash
SHIPSHAPE_PASSWORD='ChangeMe-123456' \
docker compose exec -e SHIPSHAPE_PASSWORD \
  backend python -m app.cli create-user \
  --email owner@example.com --claim-unowned
```

Then log in at `http://localhost:8080/login`.

## 3. First project

1. Open **项目库 / Projects**.
2. Upload a `.zip` project.
3. Open the project and click **开始扫描**.
4. Inspect Findings and the remediation plan.
5. Open **审批中心**, approve a pending action.
6. Return to the scan and click **恢复工作流**.
7. Open **审查报告** to view verification and risks.

A deterministic demo fixture can be generated with:

```bash
python scripts/make_demo_zip.py -o /tmp/shipshape-demo.zip
```

## Manual local development

```bash
cp .env.example .env
# Set DATABASE_URL to your local PostgreSQL, e.g.
# postgresql+asyncpg://shipshape:shipshape@127.0.0.1:5432/shipshape

cd backend
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/alembic upgrade head

SHIPSHAPE_PASSWORD='ChangeMe-123456' \
  .venv/bin/python ../scripts/create_user.py \
  --email owner@example.com --claim-unowned

.venv/bin/uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev -- --host 0.0.0.0 --port 5173
```

Open `http://127.0.0.1:5173/login`.

## Docker operations

If `make` is available:

```bash
make up              # create .env if needed, build and start
make user EMAIL=owner@example.com
make logs
make ps
make down            # keeps named volumes
```

If `make` is not installed, use the equivalent direct commands above. Do not
use `docker compose down -v` unless you intend to delete the database, stored
projects and workspaces.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Login page has no button | Hard refresh; confirm `/login`; old bundle cache |
| Login fails | Create an account with `python -m app.cli create-user` |
| AI disabled | Check `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` in `.env`; restart backend |
| Database connection failed | Check `.env` and Compose DB health; host port is 55432 |
| `127.0.0.1` fails in hosted workspace | Use the workspace port-forward URL, not the container IP |
| Port already in use | Override `BACKEND_PORT`, `FRONTEND_PORT`, `POSTGRES_PORT` |

## Security boundaries

- Single-account authentication and project ownership, not multi-tenant RBAC.
- The executor is a file copy with fixed commands and resource limits, not a
  container sandbox.
- Do not expose this development setup directly to the public internet.
- Never commit `.env`, API keys or uploaded project data.
