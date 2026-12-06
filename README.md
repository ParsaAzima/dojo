# Dojo — Gym & Club Management API

![coverage](https://img.shields.io/badge/coverage-96%25-brightgreen)
![typing: mypy strict](https://img.shields.io/badge/typing-mypy%20strict-blue)
![tests](https://img.shields.io/badge/tests-224%20passing-brightgreen)

A pragmatic, production-shaped **MVP REST API** for managing a gym / martial
arts club. Built with **FastAPI**, **SQLAlchemy 2 (async)** and **SQLite** by
default, so it runs anywhere with a single command.

> Status: v1.1.0 — the full gym feature set, developer-experience hardening and
> the technical-debt pass are shipped (strict typing, a coverage gate,
> constraint races mapped to `409`, database checks, a club timezone and
> paginated class lists); see [ROADMAP.md](ROADMAP.md).

## Features

- JWT authentication with role-based access (`admin`, `trainer`, `receptionist`,
  `member`), refresh-token rotation, logout and password reset
- Member registry with search, filters, pagination and soft deactivation
- Membership plans + subscriptions with automatic end-date calculation,
  overlap protection, automatic expiry and freeze/resume with history
- Weekly recurring class templates that generate future sessions on demand
- Promotional discount codes (percentage or fixed) with validity windows,
  usage limits and optional plan restriction, applied when selling a plan
- Multi-branch clubs: branch locations with staff, member and class scoping
- Class scheduling and capacity-aware bookings (book / cancel / attend / no-show)
- Waitlists for full classes with automatic promotion and a notification
- Front-desk check-in / check-out with membership and session-limit validation
- QR check-in with short-lived signed member tokens
- Trainer availability windows and 1:1 private session booking
- Member avatar uploads to local or S3-compatible storage
- Family billing accounts with shared payments and membership history
- Payment records (cash / card / online), completion, refunds and receipts
- Member self-service: profile, membership, visit/payment/booking history,
  class booking and receipt download
- Dashboard summary for the front desk
- Notification outbox with a polling worker: membership-expiry and
  pending-payment reminders, welcome message, console/SMTP email and
  console/Kavenegar/webhook SMS adapters, delivery history and retries
- Hardening: per-IP rate limiting, login throttling, audit log, security headers
- Management reports: revenue by period/method, attendance by member/class/
  trainer, trainer utilisation, expiring and churned memberships
- Streaming CSV exports and downloadable PDF payment receipts
- Production readiness: PostgreSQL profile, JSON request logs with ids and
  latency, readiness probe tied to the Alembic revision, backup/restore
  scripts, optional Sentry reporting and a CI image build
- Alembic migrations, Docker deployment, CI and a 224-test pytest suite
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

Open <http://127.0.0.1:8000/docs> for the interactive Swagger UI (use the
**Authorize** button with the demo credentials below).

Demo credentials created by the seed script:

| Email                  | Password     | Role         |
| ---------------------- | ------------ | ------------ |
| `admin@dojo.example.com` | `admin12345` | admin        |
| `coach@dojo.example.com` | `coach12345` | trainer      |
| `desk@dojo.example.com`  | `desk12345`  | receptionist |

> ⚠️ Change the demo credentials and `DOJO_SECRET_KEY` before any real deployment.

## Web app

The management UI lives in `frontend/` (React 19, Vite, TanStack Router/Query,
Tailwind and shadcn/ui). It talks to the API through Vite's dev proxy, so start
the API first and then the frontend:

```bash
# terminal 1 — API on 127.0.0.1:8000
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

# terminal 2 — UI on 127.0.0.1:5173
cd frontend
npm ci
npm run dev
```

Open <http://127.0.0.1:5173> and sign in with one of the demo accounts above.
`/api` and `/media` are proxied to the API, and the session is kept in
first-party cookies with automatic refresh-token rotation.

Screens: dashboard, members, families and their shared billing accounts,
check-ins, classes and bookings, memberships (sell / freeze / cancel), plans,
discount codes, payments and receipts, reports with CSV exports, the notification outbox with manual runs and retries, staff
accounts, branches, the admin audit log and account settings.

```bash
npm run build   # type-check + production bundle
npm run lint
```

Money and dates follow the club's display settings from `GET /api/v1/club`:
set `DOJO_CLUB_CURRENCY` (an ISO 4217 code such as `IRR`, `USD`, `EUR`) and
`DOJO_CLUB_LOCALE=fa` to get Persian digits, Jalali dates and a right-to-left
layout (the UI copy itself stays English for now). Amounts are never converted,
only relabelled.

The sidebar and the action buttons follow the same role rules as the API: an
**admin** sees staff accounts and can refund payments; a **receptionist** runs
members, sales, check-ins and payments; a **trainer** gets read-only lists plus
scheduling. A forbidden route or API call lands on the `/403` page.

### Production (Docker)

`docker compose up --build` starts the API, the notification worker and the web
app; open <http://127.0.0.1:8080>. The nginx image serves the built SPA, falls
back to `index.html` for client-side routes and proxies `/api` and `/media` to
the API container, so no CORS setup is needed. Set `DOJO_SECRET_KEY` before any
real deployment.

## API overview

All routes are prefixed with `/api/v1`.

### Auth & staff

| Method | Path                     | Access | Description                             |
| ------ | ------------------------ | ------ | --------------------------------------- |
| POST   | `/auth/login`            | public | JSON login, returns an access + refresh pair |
| POST   | `/auth/token`            | public | OAuth2 form login (Swagger)             |
| POST   | `/auth/refresh`          | public | Rotate a refresh token                  |
| POST   | `/auth/accept-invite`    | public | Activate a member account               |
| POST   | `/auth/forgot-password`  | public | Request a password reset link           |
| POST   | `/auth/reset-password`   | public | Set a new password with the token       |
| GET    | `/auth/me`               | any    | Current authenticated account           |
| GET    | `/club`                  | any    | Club name, timezone, currency, locale   |
| POST   | `/auth/logout`           | any    | Revoke all sessions for the account     |
| POST   | `/auth/change-password`  | any    | Change password, revoke other sessions  |
| POST   | `/users`                 | admin  | Create a staff account                  |
| GET    | `/users`                 | admin  | List / search staff                     |
| GET    | `/users/{id}`            | admin  | Get a staff account                     |
| PATCH  | `/users/{id}`            | admin  | Update role / name / active state       |
| GET    | `/audit-logs`            | admin  | Read the sensitive-action audit trail   |
| POST   | `/branches`              | admin  | Create a club location                  |
| GET    | `/branches`              | staff  | List locations                          |
| GET    | `/branches/{id}`         | staff  | Location details                        |
| PATCH  | `/branches/{id}`         | admin  | Rename / deactivate a location          |

### Members, plans, memberships

| Method | Path                         | Access                 | Description                         |
| ------ | ---------------------------- | ---------------------- | ----------------------------------- |
| POST   | `/members`                   | admin, receptionist    | Register a member                   |
| GET    | `/members`                   | staff                  | Search + paginate members           |
| GET    | `/members/{id}`              | staff                  | Member details                      |
| PATCH  | `/members/{id}`              | admin, receptionist    | Update member                       |
| DELETE | `/members/{id}`              | admin, receptionist    | Soft-deactivate a member            |
| POST   | `/members/{id}/invite`       | admin, receptionist    | Invite the member to self-service   |
| POST   | `/members/{id}/photo`        | admin, receptionist    | Upload an avatar (JPEG/PNG/WebP)    |
| DELETE | `/members/{id}/photo`        | admin, receptionist    | Remove the avatar                   |
| POST   | `/members/{id}/checkin-token`| admin, receptionist    | Issue a short-lived QR token        |
| POST   | `/discounts`                 | admin                  | Create a promotional code           |
| GET    | `/discounts`                 | admin, receptionist    | List / search codes                 |
| GET    | `/discounts/{id}`            | admin, receptionist    | Code details and usage              |
| PATCH  | `/discounts/{id}`            | admin                  | Change validity, limits or active   |
| POST   | `/plans`                     | admin                  | Create a plan                       |
| GET    | `/plans`                     | staff                  | List plans                          |
| GET    | `/plans/{id}`                | staff                  | Plan details                        |
| PATCH  | `/plans/{id}`                | admin                  | Update a plan                       |
| DELETE | `/plans/{id}`                | admin                  | Deactivate a plan                   |
| POST   | `/memberships`               | admin, receptionist    | Sell a plan / open a subscription   |
| GET    | `/memberships`               | staff                  | List, filter by member / status     |
| GET    | `/memberships/{id}`          | staff                  | Membership details                  |
| POST   | `/memberships/{id}/cancel`   | admin, receptionist    | Cancel an active membership         |
| POST   | `/memberships/{id}/freeze`   | admin, receptionist    | Pause a membership for N days       |
| POST   | `/memberships/{id}/unfreeze` | admin, receptionist    | Resume and restore unused days      |
| GET    | `/memberships/{id}/freezes`  | staff                  | Freeze history for a membership     |

### Classes, bookings, check-ins

| Method | Path                                | Access              | Description                          |
| ------ | ----------------------------------- | ------------------- | ------------------------------------ |
| POST   | `/classes`                          | admin, trainer      | Schedule a class                     |
| POST   | `/class-templates`                  | admin, trainer      | Weekly schedule + generated sessions |
| GET    | `/class-templates`                  | staff               | List weekly schedules                |
| GET    | `/class-templates/{id}`             | staff               | Schedule details                     |
| PATCH  | `/class-templates/{id}`             | admin, trainer      | Update a weekly schedule             |
| POST   | `/class-templates/{id}/generate`    | admin, trainer      | Generate sessions through a date     |
| DELETE | `/class-templates/{id}`             | admin, trainer      | Stop generating future sessions      |
| GET    | `/classes`                          | staff               | List classes (upcoming / date range) |
| GET    | `/classes/{id}`                     | staff               | Class details + seat counts          |
| PATCH  | `/classes/{id}`                     | admin, trainer      | Update a class                       |
| DELETE | `/classes/{id}`                     | admin, trainer      | Cancel a class + its bookings        |
| GET    | `/classes/{id}/bookings`            | staff               | Bookings for a class (paged)          |
| POST   | `/classes/{id}/bookings`            | admin, receptionist | Book a member (capacity enforced)    |
| GET    | `/classes/{id}/waitlist`            | staff               | Waitlist for a class (paged)          |
| POST   | `/classes/{id}/waitlist`            | admin, receptionist | Queue a member for a full class      |
| DELETE | `/classes/{id}/waitlist/{entry}`    | admin, receptionist | Remove a member from the waitlist    |
| GET    | `/bookings`                         | staff               | List / filter bookings               |
| POST   | `/bookings/{id}/cancel`             | admin, receptionist | Cancel a booking                     |
| POST   | `/bookings/{id}/attend`             | staff               | Mark attended                        |
| POST   | `/bookings/{id}/no-show`            | staff               | Mark no-show                         |
| POST   | `/checkins`                         | admin, receptionist | Check a member in                    |
| POST   | `/checkins/qr`                      | admin, receptionist | Check in from a signed QR token      |
| GET    | `/checkins`                         | staff               | Visit history with date filters      |
| GET    | `/checkins/{id}`                    | staff               | Check-in details                     |
| POST   | `/checkins/{id}/checkout`           | admin, receptionist | Close an open visit                  |

### Business rules and time

- Booking a class requires an **active member**, not an active membership;
  capacity, duplicate-booking, cancelled-class and start-time checks are
  enforced in the service layer. This is intentional: drop-ins and trial
  visitors can book without a plan.
- Calendar dates (`joined_at`, default membership start, report "today") use
  `DOJO_CLUB_TIMEZONE` (default `UTC`), while stored timestamps remain naive
  UTC. Set it to e.g. `Asia/Tehran` so a late-evening check-in lands on the
  right local day.
- Unique and range rules are enforced by the database too; a racing request
  that loses the constraint check returns `409` with the standard error
  envelope.

### Branches, 1:1 sessions & families

| Method | Path                                       | Access              | Description                          |
| ------ | ------------------------------------------ | ------------------- | ------------------------------------ |
| POST   | `/trainers/{id}/availability`              | admin, trainer      | Add a weekly availability window     |
| GET    | `/trainers/{id}/availability`              | staff               | List availability windows            |
| DELETE | `/trainers/{id}/availability/{slot}`       | admin, trainer      | Retire an availability window        |
| POST   | `/private-sessions`                        | admin, receptionist | Book a 1:1 session                   |
| GET    | `/private-sessions`                        | staff               | List / filter 1:1 sessions           |
| GET    | `/private-sessions/{id}`                   | staff               | 1:1 session details                  |
| POST   | `/private-sessions/{id}/cancel`            | staff               | Cancel a scheduled session           |
| POST   | `/private-sessions/{id}/complete`          | staff               | Mark a scheduled session completed   |
| POST   | `/families`                                | admin, receptionist | Open a family billing account        |
| GET    | `/families`                                | staff               | List / search families               |
| GET    | `/families/{id}`                           | staff               | Family with its members              |
| PATCH  | `/families/{id}`                           | admin, receptionist | Update billing details / deactivate  |
| POST   | `/families/{id}/members`                   | admin, receptionist | Attach a member to the family        |
| DELETE | `/families/{id}/members/{member}`          | admin, receptionist | Detach a member                      |
| GET    | `/families/{id}/summary`                   | staff               | Members, memberships and paid total  |
| GET    | `/families/{id}/payments`                  | staff               | Payments across the family           |
| GET    | `/families/{id}/memberships`               | staff               | Membership history of the family     |

### Payments & dashboard

| Method | Path                    | Access              | Description                     |
| ------ | ----------------------- | ------------------- | ------------------------------- |
| POST   | `/payments`             | admin, receptionist | Record a payment                |
| GET    | `/payments`             | admin, receptionist | List / filter payments          |
| GET    | `/payments/{id}`        | admin, receptionist | Payment details                 |
| POST   | `/payments/{id}/pay`    | admin, receptionist | Complete a pending payment      |
| POST   | `/payments/{id}/refund` | admin               | Refund a paid payment           |
| GET    | `/dashboard/summary`    | staff               | Front-desk KPIs and revenue     |

### Reports & exports (staff)

| Method | Path                                | Access              | Description                                  |
| ------ | ----------------------------------- | ------------------- | -------------------------------------------- |
| GET    | `/reports/revenue`                  | admin, receptionist | Revenue by day/week/month and method         |
| GET    | `/reports/attendance/members`       | staff               | Class attendance per member                  |
| GET    | `/reports/attendance/classes`       | staff               | Attendance and fill rate per class           |
| GET    | `/reports/attendance/trainers`      | staff               | Attendance per trainer                       |
| GET    | `/reports/trainers/utilisation`     | staff               | Booked seats vs capacity over time           |
| GET    | `/reports/memberships`              | staff               | Expiring and churned memberships             |
| GET    | `/reports/exports/{report}.csv`     | staff               | Streamed CSV (`revenue`, `payments`, …)      |
| GET    | `/payments/{id}/receipt.pdf`        | admin, receptionist | PDF receipt                                  |
| GET    | `/me/payments/{id}/receipt.pdf`     | member              | Own PDF receipt                              |

### Member self-service (member accounts)

| Method | Path                              | Description                        |
| ------ | --------------------------------- | ---------------------------------- |
| GET    | `/me/profile`                     | My member profile                  |
| GET    | `/me/membership`                  | My active membership               |
| GET    | `/me/family`                      | My family billing account          |
| GET    | `/me/checkins`                    | My visit history                   |
| GET    | `/me/payments`                    | My payments                        |
| GET    | `/me/payments/{id}/receipt`       | Download a receipt (`text/plain`)  |
| GET    | `/me/bookings`                    | My class bookings                  |
| POST   | `/me/bookings`                    | Book a class (needs a membership)  |
| POST   | `/me/bookings/{id}/cancel`        | Cancel my booking                  |
| GET    | `/me/notifications`               | My notification inbox              |
| GET    | `/me/waitlist`                    | My waitlist entries                |
| POST   | `/me/waitlist`                    | Join the waitlist of a full class  |
| DELETE | `/me/waitlist/{id}`               | Leave a waitlist                   |

### Notifications (staff)

| Method | Path                          | Access              | Description                          |
| ------ | ----------------------------- | ------------------- | ------------------------------------ |
| GET    | `/notifications`              | admin, receptionist | Outbox history with filters          |
| GET    | `/notifications/{id}`         | admin, receptionist | One message with its delivery state  |
| POST   | `/notifications/{id}/retry`   | admin               | Re-queue a failed or stuck message   |
| POST   | `/notifications/run`          | admin               | Generate reminders and deliver now   |

## Behaviour notes

- **Timestamps** are handled in UTC. SQLite stores them without timezone info,
  so the API accepts and returns naive UTC datetimes.
- **Members and plans are soft-deleted** (`status=inactive` / `is_active=false`)
  so historical memberships, bookings and payments stay intact.
- **Memberships** reject overlapping active subscriptions and are expired
  automatically when their end date passes.
- **Bookings** require an active member and enforce class capacity. Re-booking a
  cancelled seat reuses the existing record instead of creating a duplicate.
  Member self-service booking additionally requires an active membership.
- **Recurring schedules** are weekly `class-templates`. Creating one fills the
  next four weeks immediately; `POST /class-templates/{id}/generate?until=`
  extends the horizon and only creates missing future occurrences. Stopping a
  template keeps the sessions it already generated.
- **Waitlists** only accept members once a class is full. Cancelling a booking or
  raising the capacity promotes the longest-waiting member to a real booking and
  queues a notification; cancelling the class clears the queue.
- **Freezes** pause an active membership for 1–180 days, push its end date out by
  the same number of days and record the period. A frozen membership blocks
  check-ins and class booking until it is resumed; resuming early gives back the
  unused days and keeps the planned period in the history.
- **Check-ins** require an active membership; when a plan defines
  `sessions_limit`, each check-in consumes one session. QR check-in uses a
  member-scoped JWT valid for `DOJO_CHECKIN_TOKEN_TTL_SECONDS` (default 120);
  the token is only a shortcut, the same membership rules apply.
- **Discount codes** take either `percent_off` or `amount_off` (never both),
  may be limited to one plan, a validity window and a maximum number of uses,
  and are applied to the plan price when the membership is sold. A sale with
  a code cannot also pass an explicit `price_paid`.
- **Branches** are optional. A staff account assigned to a branch only sees and
  writes members, classes and check-ins for that branch; admins and staff
  without a branch see everything. Members and classes inherit the branch of
  the staff account that creates them.
- **Private sessions** must start in the future, fit entirely inside one of the
  trainer's weekly availability windows, and not overlap another scheduled
  session for the same trainer.
- **Avatars** are validated (JPEG/PNG/WebP, `DOJO_PHOTO_MAX_BYTES`) and stored
  in `media/` by default, served at `/media`. Set
  `DOJO_STORAGE_BACKEND=s3` with the `DOJO_S3_*` settings to use a bucket; the
  S3 client is an optional `boto3` dependency and is imported on first use.
- **Families** share a billing account: a member can belong to one family at a
  time, and the family endpoints aggregate payments, memberships and the total
  paid across those members. Members can read their own account at `/me/family`.
- **Tokens**: access tokens are short-lived (30 min) and carry a key id; refresh
  tokens rotate on every use and reusing a rotated token revokes the family.
  Logout, password change and reset bump `token_version`, invalidating every
  outstanding access token.
- **Login throttling** locks an email or IP for a while after repeated failures;
  **rate limiting** caps auth and write requests per IP per minute.
- **Member accounts** are created only through `POST /members/{id}/invite` and
  activated with `POST /auth/accept-invite`; member tokens cannot reach staff
  endpoints and vice versa.
- **Invite/reset links** are stored hashed and are single-use. They do not go
  through the notification outbox yet, so development builds return the reset
  token in the response; production builds never do.
- **Reports** accept `date_from`/`date_to` (default: the last 30 days) and
  cover paid money only. `/dashboard/summary` also accepts the same range and
  adds a comparison with the equally long previous period. CSV exports use
  `StreamingResponse` and page raw rows, so large ranges are not buffered;
  `revenue` and `payments` exports are finance-only. PDF receipts are a
  dependency-free one-page format with Latin-1 text (non-Latin names are
  replaced until a richer PDF library is added).
- **Notifications** are queued in an outbox and delivered by the background
  worker (`python -m app.workers.notifications`). Reminders are idempotent per
  membership window, retries back off exponentially, and failed messages stay
  visible for an admin retry. Nothing talks to an SMS/email provider inside a
  request handler.
- **Sensitive staff actions** (refunds, deactivations, role changes, membership
  and class cancellations, invites) are written to an append-only audit log.
- **Schema management**: for convenience the app creates missing tables in
  development. Production deployments must set
  `DOJO_AUTO_CREATE_TABLES=false` and rely on `alembic upgrade head`; startup
  refuses an insecure production configuration.

## Project layout

```
app/
├── api/v1/          # HTTP routers (auth, members, plans, classes, …)
├── core/            # config, security, dependencies
├── db/              # engine, session, declarative base
├── models/          # SQLAlchemy models
├── schemas/         # Pydantic request/response schemas
├── services/        # domain logic (memberships, bookings, check-ins, …)
├── workers/         # background notification worker
└── main.py          # app factory, lifespan, router wiring
migrations/          # Alembic
scripts/             # seed and utility scripts
tests/               # pytest suite
```

## Development

```bash
make install        # uv sync
make dev            # uvicorn on http://127.0.0.1:8000 with reload
make test           # full suite with the coverage gate (95%+)
make test-fast      # quick subset used by the pre-push hook
make lint           # ruff check + ruff format --check
make format         # ruff format + fix
make typecheck      # mypy --strict on app/
make migrate        # alembic upgrade head
make seed           # demo data
make check          # lint + typecheck + tests
```

Without `make` (for example on Windows without GNU Make), the individual
commands are `uv run ruff check app scripts tests`, `uv run ruff format --check
app scripts tests`, `uv run mypy app`, `uv run pytest -q --cov=app`, and
`uv run alembic upgrade head`.

```bash
uv run pre-commit install                 # Ruff on commit, fast tests on push
uv run pre-commit run --all-files
uv run alembic revision --autogenerate -m "change description"

# drain the notification outbox (separate process, poll interval from settings)
uv run python -m app.workers.notifications
```

Coverage is measured with the `sysmon` core (configured in `pyproject.toml`);
the default tracer can miss awaited coroutine bodies. CI runs lint, format,
`mypy --strict` and the coverage gate.

### Load smoke test

After starting a seeded server, exercise concurrent bookings or check-ins
through the real API (creates throwaway members itself):

```bash
uv run python scripts/load_smoke.py --scenario bookings --requests 100 --concurrency 10
uv run python scripts/load_smoke.py --scenario checkins --requests 50 --concurrency 5
```

### Changelog

`CHANGELOG.md` is generated from conventional commits:

```bash
git-cliff -o CHANGELOG.md
```

## Docker

```bash
docker compose up --build
```

Compose runs PostgreSQL 16, the API and the notification worker. The API is
exposed on <http://localhost:8000>; migrations run automatically on container
start and Postgres data lives in the `dojo-pgdata` volume. Set
`POSTGRES_PASSWORD` and `DOJO_SECRET_KEY` before exposing the stack.

## Production

Configuration lives in environment variables; `.env.production.example` is a
template. The startup checklist:

1. `DOJO_ENV=production` with a random `DOJO_SECRET_KEY` of at least 32 bytes,
   and `DOJO_CLUB_TIMEZONE` set to the club's IANA timezone (default `UTC`)
2. `DOJO_AUTO_CREATE_TABLES=false` — the schema is owned by Alembic
3. `DOJO_DATABASE_URL=postgresql+asyncpg://…` and tuned pool sizes
4. Explicit `DOJO_CORS_ORIGINS`, SMTP/SMS provider settings, optional Sentry DSN
5. `uv run alembic upgrade head`, then start the API behind a TLS proxy and the
   notification worker (`python -m app.workers.notifications`)
6. Probe `/health` for liveness and `/health/ready` for readiness — the latter
   returns `503` until the database answers and the Alembic revision matches
   the code (`migration.current == migration.head`)

Each request is logged as one JSON object with `request_id`, method, path,
status and `duration_ms`; clients may send `X-Request-ID` and get it echoed
back, and slow requests are logged at warning level (`DOJO_SLOW_REQUEST_MS`).
Set `DOJO_SENTRY_DSN` to report errors and traces to Sentry.

Backups and restores:

```bash
uv run python -m scripts.backup --keep 14
uv run python -m scripts.restore --input backups/dojo-20261205-030000.db
```

SQLite backups use the online backup API (safe while the API runs); PostgreSQL
uses `pg_dump`/`pg_restore` custom-format archives. A daily cron entry:

```cron
0 3 * * * cd /srv/dojo && uv run python -m scripts.backup --keep 14
```

## License

Private project — all rights reserved.
