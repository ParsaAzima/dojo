from httpx import AsyncClient

from app.core.security import create_access_token
from app.services.checkin_tokens import create_checkin_token


async def _token(client: AsyncClient, headers: dict, member_id: int) -> dict:
    response = await client.post(
        f"/api/v1/members/{member_id}/checkin-token", headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_qr_token_checks_member_in(
    client: AsyncClient, admin_headers, membership: dict, member: dict
) -> None:
    body = await _token(client, admin_headers, member["id"])
    assert body["token"]
    assert body["expires_at"]

    redeemed = await client.post(
        "/api/v1/checkins/qr",
        headers=admin_headers,
        json={"token": body["token"]},
    )
    assert redeemed.status_code == 201, redeemed.text
    assert redeemed.json()["member_id"] == member["id"]
    assert redeemed.json()["membership_id"] == membership["id"]

    again = await client.post(
        "/api/v1/checkins/qr",
        headers=admin_headers,
        json={"token": body["token"]},
    )
    assert again.status_code == 409
    assert "already checked in" in again.json()["detail"].lower()


async def test_qr_token_rejects_bad_signature_and_wrong_type(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    malformed = await client.post(
        "/api/v1/checkins/qr",
        headers=admin_headers,
        json={"token": "not-a-valid-jwt-token"},
    )
    assert malformed.status_code == 401

    access_token = create_access_token(str(member["id"]))
    wrong_type = await client.post(
        "/api/v1/checkins/qr", headers=admin_headers, json={"token": access_token}
    )
    assert wrong_type.status_code == 401

    expired, _ = create_checkin_token(member["id"], ttl_seconds=-5)
    stale = await client.post(
        "/api/v1/checkins/qr", headers=admin_headers, json={"token": expired}
    )
    assert stale.status_code == 401


async def test_expired_membership_blocks_qr_check_in(
    client: AsyncClient, admin_headers, plan: dict
) -> None:
    created = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={"first_name": "QR", "last_name": "Member", "phone": "09120000501"},
    )
    assert created.status_code == 201
    no_membership = await _token(client, admin_headers, created.json()["id"])
    denied = await client.post(
        "/api/v1/checkins/qr",
        headers=admin_headers,
        json={"token": no_membership["token"]},
    )
    assert denied.status_code == 403
    assert "membership" in denied.json()["detail"].lower()

    token = await _token(client, admin_headers, created.json()["id"])
    inactive = await client.patch(
        f"/api/v1/members/{created.json()['id']}",
        headers=admin_headers,
        json={"status": "inactive"},
    )
    assert inactive.status_code == 200
    rejected = await client.post(
        "/api/v1/checkins/qr", headers=admin_headers, json={"token": token["token"]}
    )
    assert rejected.status_code == 400
