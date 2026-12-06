.PHONY: install dev test test-fast lint format typecheck migrate seed load-smoke check worker web web-build

install:
	uv sync

dev:
	uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

test:
	uv run pytest -q --cov=app --cov-report=term-missing

test-fast:
	uv run pytest -q -x tests/test_auth.py tests/test_members.py tests/test_plans_memberships.py

lint:
	uv run ruff check app scripts tests
	uv run ruff format --check app scripts tests

format:
	uv run ruff format app scripts tests
	uv run ruff check --fix app scripts tests

typecheck:
	uv run mypy app

migrate:
	uv run alembic upgrade head

seed:
	uv run python -m scripts.seed

load-smoke:
	uv run python scripts/load_smoke.py

worker:
	uv run python -m app.workers.notifications

web:
	cd frontend && npm run dev

web-build:
	cd frontend && npm ci && npm run build

check: lint typecheck test
