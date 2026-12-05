"""Load smoke test for the booking and QR check-in endpoints.

This is a dependency-free alternative to k6/locust that runs against a live
server (start it with ``make dev`` and seed demo data first).

Examples
--------
    uv run python scripts/load_smoke.py --scenario bookings --requests 100 --concurrency 10

    uv run python scripts/load_smoke.py --scenario checkins --requests 50 --concurrency 5

The script creates its own throwaway members, plan, membership and class
session through the API, so it only needs an admin account. It exits non-zero
when any request fails unexpectedly.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

DEFAULT_EMAIL = "admin@dojo.example.com"
DEFAULT_PASSWORD = "admin12345"


@dataclass
class LoadResult:
    latencies: list[float] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    statuses: dict[int, int] = field(default_factory=dict)

    def record(self, status_code: int, elapsed: float) -> None:
        self.latencies.append(elapsed)
        self.statuses[status_code] = self.statuses.get(status_code, 0) + 1

    def report(self) -> None:
        if not self.latencies:
            print("no requests were sent")
            return
        ordered = sorted(self.latencies)
        p50 = ordered[int(len(ordered) * 0.50) - 1]
        p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95) - 1)]
        p99 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.99) - 1)]
        print(f"requests : {len(ordered)}")
        print(f"statuses : {self.statuses}")
        print(f"mean     : {statistics.fmean(ordered) * 1000:.1f} ms")
        print(f"p50      : {p50 * 1000:.1f} ms")
        print(f"p95      : {p95 * 1000:.1f} ms")
        print(f"p99      : {p99 * 1000:.1f} ms")
        print(f"max      : {ordered[-1] * 1000:.1f} ms")
        if self.failures:
            print(f"failures : {len(self.failures)}")
            for message in self.failures[:5]:
                print(f"  - {message}")


async def login(client: httpx.AsyncClient, email: str, password: str) -> dict[str, str]:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    response.raise_for_status()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def create_members(
    client: httpx.AsyncClient, headers: dict[str, str], count: int
) -> list[int]:
    member_ids: list[int] = []
    run_suffix = int(time.time() * 1000) % 10**6
    for index in range(count):
        phone = f"09{run_suffix:06d}{index % 1000:03d}"
        response = await client.post(
            "/api/v1/members",
            headers=headers,
            json={
                "first_name": "Load",
                "last_name": f"Test{index}",
                "phone": phone,
            },
        )
        response.raise_for_status()
        member_ids.append(response.json()["id"])
    return member_ids


async def create_class(client: httpx.AsyncClient, headers: dict[str, str], seats: int) -> int:
    starts_at = datetime.now(UTC).replace(tzinfo=None) + timedelta(days=1)
    response = await client.post(
        "/api/v1/classes",
        headers=headers,
        json={
            "name": f"Load smoke {time.time():.0f}",
            "starts_at": starts_at.isoformat(),
            "ends_at": (starts_at + timedelta(hours=1)).isoformat(),
            "capacity": seats,
        },
    )
    response.raise_for_status()
    return int(response.json()["id"])


async def create_memberships(
    client: httpx.AsyncClient, headers: dict[str, str], member_ids: list[int], plan_id: int
) -> None:
    for member_id in member_ids:
        response = await client.post(
            "/api/v1/memberships",
            headers=headers,
            json={"member_id": member_id, "plan_id": plan_id},
        )
        response.raise_for_status()


async def create_plan(client: httpx.AsyncClient, headers: dict[str, str]) -> int:
    response = await client.post(
        "/api/v1/plans",
        headers=headers,
        json={
            "name": f"Load plan {time.time():.0f}",
            "duration_days": 30,
            "price": "10.00",
        },
    )
    response.raise_for_status()
    return int(response.json()["id"])


async def timed_request(
    client: httpx.AsyncClient,
    result: LoadResult,
    method: str,
    path: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    expected: tuple[int, ...],
) -> None:
    started = time.perf_counter()
    try:
        response = await client.request(method, path, headers=headers, json=payload)
    except httpx.HTTPError as exc:  # pragma: no cover - transport failure
        result.failures.append(f"{path}: {exc}")
        return
    result.record(response.status_code, time.perf_counter() - started)
    if response.status_code not in expected:
        result.failures.append(f"{path}: {response.status_code} {response.text[:160]}")


async def run(args: argparse.Namespace) -> LoadResult:
    result = LoadResult()
    async with httpx.AsyncClient(base_url=args.base_url, timeout=30.0) as client:
        headers = await login(client, args.email, args.password)
        member_ids = await create_members(client, headers, args.requests)
        print(f"created {len(member_ids)} members at {args.base_url}")

        if args.scenario == "bookings":
            session_id = await create_class(client, headers, args.requests)
            path = f"/api/v1/classes/{session_id}/bookings"
            expected = (200, 201)
        else:
            plan_id = await create_plan(client, headers)
            await create_memberships(client, headers, member_ids, plan_id)
            path = "/api/v1/checkins"
            expected = (200, 201)

        semaphore = asyncio.Semaphore(args.concurrency)

        async def one(member_id: int) -> None:
            async with semaphore:
                await timed_request(
                    client,
                    result,
                    "POST",
                    path,
                    headers,
                    {"member_id": member_id},
                    expected,
                )

        started = time.perf_counter()
        await asyncio.gather(*(one(member_id) for member_id in member_ids))
        wall = time.perf_counter() - started
        print(f"scenario : {args.scenario}")
        print(f"wall     : {wall:.2f}s ({len(member_ids) / wall:.1f} req/s)")
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="API origin")
    parser.add_argument("--email", default=DEFAULT_EMAIL, help="admin email")
    parser.add_argument("--password", default=DEFAULT_PASSWORD, help="admin password")
    parser.add_argument(
        "--scenario",
        choices=["bookings", "checkins"],
        default="bookings",
        help="which endpoint to exercise",
    )
    parser.add_argument("--requests", type=int, default=100, help="number of concurrent members")
    parser.add_argument(
        "--concurrency",
        type=int,
        default=10,
        help="maximum in-flight requests",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.requests < 1 or args.concurrency < 1:
        raise SystemExit("--requests and --concurrency must be positive")
    result = asyncio.run(run(args))
    result.report()
    return 1 if result.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
