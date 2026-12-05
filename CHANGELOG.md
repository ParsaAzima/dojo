# Changelog

All notable changes to this project are documented here. The file is generated
from conventional commits with [git-cliff](https://git-cliff.org):
`git-cliff -o CHANGELOG.md`.

## [1.1.0] - 2026-12-05

### Added

- Database check constraints for membership dates, class capacity/window and
  payment amounts, with an Alembic migration and a downgrade path
- `DOJO_CLUB_TIMEZONE` so join dates, membership starts and report defaults
  follow the club's local calendar instead of UTC
- Pagination (`skip`/`limit` with total) for a class's bookings and waitlist
- Response examples for members, plans and class sessions in OpenAPI
- CI job that applies, rolls back and re-applies every migration on PostgreSQL

### Fixed

- Constraint races are now caught globally and return `409` with the standard
  error envelope instead of a 500

### Changed

- Replaced duplicated reload helpers with a single service helper
- Documented that booking requires an active member, not an active membership

## [1.0.0] - 2026-12-05

### Added

- Enforced a 95%+ statement coverage gate (`fail_under = 85`) and wired it into CI
- `mypy --strict` configuration for `app/` with zero type errors
- Pre-commit hooks: Ruff lint and format on commit, fast test subset on push
- `Makefile` targets for install, dev, test, lint, format, typecheck, migrate,
  seed and the load smoke test
- Consistent error envelope (`detail` plus a machine-readable `error.code`) for
  HTTP, validation and rate-limit errors
- OpenAPI request examples for login, members, plans, memberships, classes,
  payments, check-in and discount codes
- git-cliff configuration for generating this changelog
- `scripts/load_smoke.py` load smoke test for bookings and QR check-ins
- Dependabot configuration and a coverage badge

### Changed

- Formatted the whole repository with `ruff format`
- Coverage runs use the `sysmon` core so awaited coroutine bodies are measured

## [0.6.0] - 2026-11-20

### Added

- Promotional discount codes with validity windows and usage limits
- Multi-branch clubs with staff, member and class scoping
- QR check-in with short-lived signed member tokens
- Trainer availability windows and 1:1 private session booking
- Member avatar uploads (local or S3-compatible storage)
- Family billing accounts with shared payments and membership history

## [0.5.0] - 2026-11-10

### Added

- Weekly recurring class templates and a waitlist with automatic promotion
- Membership freeze and resume with history
- PostgreSQL compose profile and production image build in CI
- Database backup and restore scripts
- JSON request logs, readiness probe, optional Sentry and reporting indexes
- Dashboard period comparison, CSV reports and PDF receipts
- Notification outbox, polling worker, email/SMS providers and reminders

## [0.3.0] - 2026-10-28

### Added

- Member self-service profile, history, class booking and receipt download
- Account invites and single-use password reset tokens
- JWT `kid` rotation, security headers and HSTS in production
- Audit log for sensitive staff actions and per-IP rate limiting
- Login throttling, session revocation and refresh-token reuse detection

## [0.2.0] - 2026-10-15

### Added

- Refresh-token rotation, logout and password change
- Production configuration guardrails and 32-byte secret requirement
- Async pytest suite covering all MVP flows and a CI workflow
- Alembic migrations and container deployment

## [0.1.0] - 2026-10-01

### Added

- JWT authentication, staff roles and admin user management
- Members, plans, memberships, classes, bookings, check-ins and payments
- Front-desk dashboard and demo seed data
- Settings, async database layer and FastAPI application skeleton
