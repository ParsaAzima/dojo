# Dojo — Roadmap

MVP scope: a usable REST API for a gym / martial arts club (members, plans,
memberships, classes & bookings, check-ins, payments, dashboard) built with
FastAPI and SQLAlchemy.

Legend: `[x]` done · `[ ]` todo · priorities: **P0** must-have, **P1** next,
**P2** nice-to-have.

## Milestones

| Version | Theme                        | Scope                                        |
| ------- | ---------------------------- | -------------------------------------------- |
| v0.1.0  | MVP                          | Phases 0–8 (shipped)                         |
| v0.2.0  | Secure & observable          | Phase 9 + logging/readiness from Phase 13    |
| v0.3.0  | Self-service & retention     | Phases 10–11                                 |
| v0.4.0  | Reporting & production       | Phase 12 + database/backup work in Phase 13  |
| v1.0.0  | Multi-branch club management | Selected items from Phase 14 + 15            |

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
- [x] Alembic migrations
- [x] Dockerfile + docker-compose (API + DB volume)
- [x] CI workflow (lint + tests)

## Phase 8 — Tests & Quality

- [x] Pytest fixtures with isolated async test database
- [x] Auth flow tests
- [x] Members / plans / memberships tests
- [x] Bookings, check-ins, payments, dashboard tests

## Phase 9 — Security & account lifecycle (v0.2.0)

- [ ] **(P0)** Refresh tokens with rotation and `POST /auth/refresh`; shorten access-token TTL
- [ ] **(P0)** `POST /auth/logout` with token revocation (`jti` denylist or `token_version` on `User`)
- [ ] **(P0)** `POST /auth/change-password` requiring the current password; revoke older sessions
- [ ] **(P0)** Production config guard: refuse to boot with the default `SECRET_KEY` or `auto_create_tables=true`
- [ ] **(P0)** Enforce `DOJO_SECRET_KEY` length ≥ 32 bytes and fail fast in production
- [ ] **(P1)** Login throttling: per-email and per-IP backoff after repeated failures
- [ ] **(P1)** Rate limiting on auth, booking and payment endpoints
- [ ] **(P1)** Audit log table + read endpoint for sensitive actions (refund, deactivate, role change, manual status edits)
- [ ] **(P1)** Security headers middleware (HSTS in production, `X-Content-Type-Options`, etc.)
- [ ] **(P2)** JWT key rotation with `kid` support
- [ ] **(P2)** Optional TOTP-based MFA for admin accounts

## Phase 10 — Member self-service (v0.3.0)

- [ ] **(P1)** `member` role/identity linked to the `Member` record (or separate member credentials)
- [ ] **(P1)** Invite/activation flow instead of admin-set passwords (`POST /auth/accept-invite`)
- [ ] **(P1)** `GET /me/profile`, `GET /me/membership`, `GET /me/checkins`, `GET /me/payments`, `GET /me/bookings`
- [ ] **(P1)** Members can book/cancel classes, respecting capacity and membership rules
- [ ] **(P1)** Password reset flow with single-use, expiring email token
- [ ] **(P2)** Member can view/download their own receipts
- [ ] **(P2)** RBAC tests proving members cannot read staff or other-member data

## Phase 11 — Notifications & retention (v0.3.0)

- [ ] **(P1)** Notification outbox table + background worker (no side effects inside request handlers)
- [ ] **(P1)** Email sender abstraction: console backend for dev, SMTP provider for prod
- [ ] **(P1)** Membership expiry reminders (7 / 3 / 1 days before) generated by a daily job
- [ ] **(P1)** Idempotent scheduler (one reminder per membership per window)
- [ ] **(P2)** Pending/failed payment reminders
- [ ] **(P2)** SMS adapter interface (provider-agnostic)
- [ ] **(P2)** Notification history endpoint + retry/failure visibility
- [ ] **(P2)** Welcome message after first check-in

## Phase 12 — Reporting & exports (v0.4.0)

- [ ] **(P1)** Revenue report grouped by day/week/month and payment method
- [ ] **(P1)** Attendance report by member, class and trainer
- [ ] **(P1)** Expiring/churned membership report
- [ ] **(P1)** CSV export endpoints with streaming responses for large ranges
- [ ] **(P2)** PDF receipt/invoice generation for a payment
- [ ] **(P2)** Dashboard date-range parameters and comparison with the previous period
- [ ] **(P2)** Trainer utilisation report (booked seats vs capacity over time)

## Phase 13 — Production readiness (v0.4.0)

- [ ] **(P0)** PostgreSQL profile: async driver, Alembic URL handling, `docker-compose` service
- [ ] **(P0)** Structured JSON logging with request IDs and latency per request
- [ ] **(P0)** `/health/ready` endpoint checking DB connectivity and current Alembic revision
- [ ] **(P0)** Backup/restore scripts (SQLite copy + `pg_dump`) with a documented cron example
- [ ] **(P1)** Sentry or OpenTelemetry tracing for errors and slow requests
- [ ] **(P1)** Docker build job in CI (currently the image is not built automatically)
- [ ] **(P1)** Index review with `EXPLAIN QUERY PLAN` for list/search endpoints
- [ ] **(P1)** Pagination guardrails: maximum `limit`, stable ordering everywhere
- [ ] **(P2)** Graceful shutdown + connection-pool tuning for Postgres
- [ ] **(P2)** `.env.production.example` and a startup config checklist in docs

## Phase 14 — Gym features (post-v0.4.0)

- [ ] **(P1)** Recurring class schedules: weekly templates that generate future sessions
- [ ] **(P1)** Waitlist for full classes with automatic promotion when a seat is freed
- [ ] **(P1)** Membership freeze/pause with adjusted end date and history
- [ ] **(P2)** Discount codes and promotional pricing, applied at membership sale
- [ ] **(P2)** Multi-branch support (locations + per-branch staff scoping)
- [ ] **(P2)** QR-code check-in using short-lived signed tokens
- [ ] **(P2)** Private 1:1 sessions and trainer availability slots
- [ ] **(P2)** Member photo/avatar upload with S3-compatible storage
- [ ] **(P2)** Family/group memberships sharing a billing account

## Phase 15 — Developer experience & quality

- [ ] **(P1)** Enforce coverage threshold (≥ 85%) in CI
- [ ] **(P1)** `mypy`/`pyright` strict mode for `app/`
- [ ] **(P1)** Pre-commit hooks (Ruff lint + format, fast tests)
- [ ] **(P1)** `Makefile`/`justfile` for `dev`, `test`, `lint`, `migrate`, `seed`
- [ ] **(P2)** Standard error envelope + OpenAPI request/response examples
- [ ] **(P2)** CHANGELOG generated with git-cliff
- [ ] **(P2)** Load smoke test (k6/locust) for booking and check-in endpoints
- [ ] **(P2)** Coverage badge and dependency-update automation

## Technical debt & known gaps

- [ ] **(P0)** Handle unique-constraint races (phone/email/booking) by catching `IntegrityError` and returning `409`
- [ ] **(P1)** Decide and document whether class booking requires an active membership (currently only an active member)
- [ ] **(P1)** Add DB check constraints: `end_date >= start_date`, `capacity > 0`, `amount > 0`
- [ ] **(P1)** Club-level timezone setting instead of assuming naive UTC everywhere
- [ ] **(P1)** Paginate class booking lists (currently returns all bookings for a session)
- [ ] **(P2)** Remove duplicated reload helpers and unify service-layer patterns
- [ ] **(P2)** Add request/response examples to the OpenAPI schema
- [ ] **(P2)** Test migration upgrade/downgrade paths in CI against a real Postgres instance

## Backlog / ideas (unprioritized)

- [ ] Equipment inventory and maintenance log
- [ ] Trainer payroll/commission calculation
- [ ] Loyalty points and referral rewards
- [ ] Mobile push notifications
- [ ] iCal/Google Calendar export for class schedules
- [ ] Persian/English message catalog for client-facing errors
- [ ] Public club landing page with class timetable
- [ ] Data anonymisation/export for GDPR-style deletion requests
