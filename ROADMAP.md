# Dojo — Roadmap

MVP scope: a usable REST API for a gym / martial arts club (members, plans,
memberships, classes & bookings, check-ins, payments, dashboard) built with
FastAPI and SQLAlchemy.

Legend: `[x]` done · `[ ]` todo

## Phase 0 — Foundation

- [x] Initialize Git repository with `main` branch
- [x] Bootstrap `uv` project (`pyproject.toml`, dev dependencies, Ruff, pytest config)
- [x] Add `.gitignore` and project documentation skeleton
- [x] Configure settings via `pydantic-settings` and `.env`
- [x] Set up async SQLAlchemy engine/session and declarative base

## Phase 1 — Authentication & Users

- [x] `User` model with roles (admin / trainer / receptionist)
- [x] Password hashing (bcrypt) and JWT access tokens
- [x] `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
- [x] `POST /api/v1/users` (admin only) for staff accounts
- [x] Role-based access guard for protected routes

## Phase 2 — Members

- [x] `Member` model (contact info, status, joined date)
- [x] CRUD endpoints with search and pagination
- [x] Soft-deactivate instead of destructive delete

## Phase 3 — Plans & Memberships

- [x] `Plan` model (duration, price, session limit)
- [x] `Membership` model linking member ↔ plan with computed end date
- [x] Create / list / cancel memberships, reject overlapping active ones
- [x] Auto-expire memberships whose end date has passed

## Phase 4 — Classes & Bookings

- [x] `ClassSession` model (trainer, time window, capacity)
- [x] CRUD for class sessions
- [x] Booking endpoints with capacity and duplicate checks
- [x] Cancel booking / mark attended

## Phase 5 — Check-ins

- [x] `CheckIn` model and check-in endpoint
- [x] Validate member is active and has a valid membership
- [x] Check-out endpoint and history with filters

## Phase 6 — Payments

- [x] `Payment` model (amount, method, status, optional membership link)
- [x] Record / list / refund payments (admin only)

## Phase 7 — Dashboard & Ops

- [x] `GET /api/v1/dashboard/summary` (members, check-ins today, revenue, expiring)
- [x] Seed script with demo data
- [ ] Alembic migrations
- [ ] Dockerfile + docker-compose (API + DB volume)
- [ ] CI workflow (lint + tests)

## Phase 8 — Tests & Quality

- [ ] Pytest fixtures with isolated async test database
- [ ] Auth flow tests
- [ ] Members / plans / memberships tests
- [ ] Bookings, check-ins, payments, dashboard tests

## Later (post-MVP)

- [ ] Refresh tokens and token revocation
- [ ] Member self-service portal (own attendance & payments)
- [ ] Notifications for expiring memberships (email/SMS)
- [ ] Reporting exports (CSV/PDF)
- [ ] PostgreSQL deployment profile
