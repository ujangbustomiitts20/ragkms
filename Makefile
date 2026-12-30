.PHONY: setup backend-setup frontend-setup start stop restart migrate seed test lint build backup restore reindex sample-data backend-dev frontend-dev

PYTHON := backend/.venv/bin/python
ALEMBIC := backend/.venv/bin/alembic
PYTEST := backend/.venv/bin/pytest
RUFF := backend/.venv/bin/ruff

setup:
	@test -f .env || cp .env.example .env
	@mkdir -p data/storage data/qdrant data/models data/backups data/tmp sample_data
	@echo "Environment siap. Jalankan 'make backend-setup && make frontend-setup' atau 'make start' (Docker)."

backend-setup:
	cd backend && uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e ".[dev]"

frontend-setup:
	cd frontend && npm install --no-audit --no-fund

start:
	docker compose up -d --build

stop:
	docker compose down

restart:
	docker compose restart

migrate:
	cd backend && .venv/bin/alembic upgrade head && .venv/bin/python -c "from app.core.database import SessionLocal; from app.services.seed import seed_database; db=SessionLocal(); print(seed_database(db)); db.close()"

backend-dev:
	cd backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

frontend-dev:
	cd frontend && npm run dev

sample-data:
	cd backend && .venv/bin/python scripts/generate_sample_dataset.py

test:
	cd backend && .venv/bin/pytest -v

lint:
	cd backend && .venv/bin/ruff check app tests scripts
	cd frontend && npm run typecheck

build:
	cd frontend && npm run build

backup:
	cd backend && .venv/bin/python scripts/ops.py backup

restore:
	@test -n "$(BACKUP_DIR)" || (echo "Gunakan: make restore BACKUP_DIR=<backup_id>" && exit 1)
	cd backend && .venv/bin/python scripts/ops.py restore "$(BACKUP_DIR)"

reindex:
	@test -n "$(KB_ID)" || (echo "Gunakan: make reindex KB_ID=<knowledge_base_uuid>" && exit 1)
	cd backend && .venv/bin/python scripts/ops.py reindex "$(KB_ID)"
