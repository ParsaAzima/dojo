# Dojo web app

Management UI for the Dojo club API, built on the shadcn-admin template
(React 19, Vite, TanStack Router/Query, Tailwind, shadcn/ui). The API must be
running on `http://127.0.0.1:8000`; Vite proxies `/api` and `/media` to it.

```bash
npm ci
npm run dev     # http://127.0.0.1:5173
npm run build   # tsc -b && vite build
npm run lint
```

Sign in with a seed account (`admin@dojo.example.com` / `admin12345`).

## Structure

- `src/routes` — TanStack Router file routes; `_authenticated/*` holds the app
  shell and screens, `(auth)` the sign-in flow.
- `src/features/*` — one folder per screen (members, families, memberships,
  classes, check-ins, payments, plans, discounts, reports, notifications,
  branches, staff, audit, settings).
- `src/lib/api.ts` — axios client with JWT injection and refresh rotation.
- `src/lib/permissions.ts` — the role rules shared by the sidebar, route guards
  and action buttons, mirroring the API's `require_roles`.
- `src/lib/format.ts` — money/date formatting helpers.

## Roles

The UI hides what the API would reject: admins manage staff and plans and can
refund; receptionists run front-desk workflows; trainers get read-only lists
plus class scheduling. A route outside your role renders `/403`.

## Production

`docker compose up --build` from the repository root serves this app through
nginx on port 8080 (see `Dockerfile` and `nginx.conf`).
