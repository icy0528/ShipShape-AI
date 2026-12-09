SHELL := /bin/sh
VENV := backend/.venv
PYTHON ?= python3

.PHONY: help init install backend-install frontend-install dev-backend dev-frontend \
        migrate revision test e2e lint build up down logs ps prod-check demo-zip \
        user clean

help:
	@echo "ShipShape AI — common commands"
	@echo "  make init           Create .env from .env.example if missing"
	@echo "  make install        Install backend (venv) and frontend dependencies"
	@echo "  make migrate        Apply Alembic migrations to DATABASE_URL"
	@echo "  make dev-backend    Run FastAPI with reload on :8000"
	@echo "  make dev-frontend   Run Vite dev server on :5173"
	@echo "  make test           Run backend unit + integration tests"
	@echo "  make e2e            Run the Phase 7 end-to-end acceptance test"
	@echo "  make lint           Run ruff"
	@echo "  make build          Type-check and build the frontend"
	@echo "  make prod-check     Print production configuration checks"
	@echo "  make demo-zip       Build /tmp/shipshape-demo.zip"
	@echo "  make up / down      Docker Compose lifecycle"
	@echo "  make user EMAIL=... Create the first Docker login account"
	@echo "  make logs           Follow Compose logs"

init:
	@if [ ! -f .env ]; then cp .env.example .env; chmod 600 .env; echo "created .env"; else echo ".env already exists"; fi
	@echo "Edit .env before production; AUTH_SECRET_KEY must be changed."

install: backend-install frontend-install

backend-install:
	cd backend && $(PYTHON) -m venv .venv && .venv/bin/python -m pip install -e ".[dev]"

frontend-install:
	cd frontend && npm install

dev-backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	cd frontend && npm run dev

migrate:
	cd backend && .venv/bin/alembic upgrade head

revision:
	cd backend && .venv/bin/alembic revision --autogenerate -m "$(m)"

test:
	cd backend && .venv/bin/pytest

e2e:
	cd backend && .venv/bin/pytest tests/integration/test_end_to_end.py -q

lint:
	cd backend && .venv/bin/ruff check .

build:
	cd frontend && npm run build

prod-check:
	cd backend && .venv/bin/python ../scripts/check_production.py

demo-zip:
	backend/.venv/bin/python scripts/make_demo_zip.py -o /tmp/shipshape-demo.zip

up: init
	docker compose up -d --build

user:
	@test -n "$(EMAIL)" || (echo "usage: make user EMAIL=you@example.com" && exit 2)
	docker compose exec -e SHIPSHAPE_PASSWORD="$$SHIPSHAPE_PASSWORD" backend \
		python -m app.cli create-user --email "$(EMAIL)" --claim-unowned

down:
	docker compose down

logs:
	docker compose logs -f

ps:
	docker compose ps

clean:
	cd backend && rm -rf .pytest_cache .ruff_cache
	cd frontend && rm -rf dist
