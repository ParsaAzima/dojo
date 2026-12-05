# Dojo — Gym & Club Management API

A pragmatic, production-shaped **MVP REST API** for managing a gym / martial
arts club. Built with **FastAPI**, **SQLAlchemy 2 (async)** and **SQLite** by
default, so it runs anywhere with a single command.

> Status: MVP under active development — see [ROADMAP.md](ROADMAP.md).

## Features (MVP)

- JWT authentication with role-based access (`admin`, `trainer`, `receptionist`)
- Member registry with search, filters and pagination
- Membership plans + subscriptions with automatic end-date calculation
- Class scheduling and capacity-aware bookings
- Front-desk check-in / check-out with membership validation
- Payment records (cash / card / online) and refunds
- Dashboard summary for the front desk
- Seed script with realistic demo data

## Tech stack

| Layer      | Choice                          |
| ---------- | ------------------------------- |
| Runtime    | Python 3.12+                    |
| Framework  | FastAPI + Uvicorn               |
| ORM        | SQLAlchemy 2.0 (async)          |
| Database   | SQLite (via `aiosqlite`)        |
| Validation | Pydantic v2 + pydantic-settings |
| Auth       | PyJWT + bcrypt                  |
| Migrations | Alembic                         |
| Tests      | pytest + pytest-asyncio + httpx |

## Quickstart

```bash
# 1. install dependencies (creates .venv)
uv sync

# 2. create your local env file
cp .env.example .env

# 3. run migrations and seed demo data
uv run alembic upgrade head
uv run python -m scripts.seed

# 4. start the API
uv run uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000/docs> for the interactive Swagger UI.

Demo credentials created by the seed script:

| Email               | Password    | Role        |
| ------------------- | ----------- | ----------- |
| admin@dojo.example.com    | `admin12345`| admin       |
| coach@dojo.example.com    | `coach12345`| trainer     |
| desk@dojo.example.com     | `desk12345` | receptionist|

> ⚠️ Change the demo credentials and `SECRET_KEY` before any real deployment.

## Project layout

```
app/
├── api/v1/          # HTTP routers (auth, members, plans, …)
├── core/            # config, security, dependencies
├── db/              # engine, session, declarative base
├── models/          # SQLAlchemy models
├── schemas/         # Pydantic request/response schemas
├── services/        # domain/business logic
└── main.py          # app factory, lifespan, router wiring
migrations/          # Alembic
scripts/             # seed and utility scripts
tests/               # pytest suite
```

## Development

```bash
uv run ruff check .
uv run pytest
```

## License

Private project — all rights reserved.
