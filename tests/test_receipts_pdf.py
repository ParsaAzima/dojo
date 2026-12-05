from httpx import AsyncClient


async def _member_with_account(
    client: AsyncClient, admin_headers: dict, *, phone: str, email: str
) -> dict:
    created = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={"first_name": "Pdf", "last_name": "Member", "phone": phone, "email": email},
    )
    assert created.status_code == 201, created.text
    member = created.json()

    invited = await client.post(
        f"/api/v1/members/{member['id']}/invite", headers=admin_headers
    )
    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invited.json()["token"], "password": "member-pass-123"},
    )
    assert accepted.status_code == 200, accepted.text
    return {
        "member": member,
        "headers": {"Authorization": f"Bearer {accepted.json()['access_token']}"},
    }


async def _payment(
    client: AsyncClient, headers: dict, *, member_id: int, amount: str
) -> dict:
    response = await client.post(
        "/api/v1/payments",
        headers=headers,
        json={
            "member_id": member_id,
            "amount": amount,
            "method": "cash",
            "status": "paid",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_pdf_receipt_for_staff_and_the_owning_member(
    client: AsyncClient, admin_headers
) -> None:
    account = await _member_with_account(
        client, admin_headers, phone="09126000041", email="pdf@example.com"
    )
    payment = await _payment(
        client, admin_headers, member_id=account["member"]["id"], amount="30.00"
    )

    staff_copy = await client.get(
        f"/api/v1/payments/{payment['id']}/receipt.pdf", headers=admin_headers
    )
    assert staff_copy.status_code == 200
    assert staff_copy.headers["content-type"] == "application/pdf"
    assert f'receipt-{payment["id"]}.pdf' in staff_copy.headers["content-disposition"]
    assert staff_copy.content.startswith(b"%PDF-1.4")
    assert staff_copy.content.rstrip().endswith(b"%%EOF")
    assert b"Payment receipt" in staff_copy.content
    assert b"30.00" in staff_copy.content

    own_copy = await client.get(
        f"/api/v1/me/payments/{payment['id']}/receipt.pdf", headers=account["headers"]
    )
    assert own_copy.status_code == 200
    assert own_copy.content.startswith(b"%PDF-1.4")

    other = await _member_with_account(
        client, admin_headers, phone="09126000042", email="pdf-other@example.com"
    )
    denied = await client.get(
        f"/api/v1/me/payments/{payment['id']}/receipt.pdf", headers=other["headers"]
    )
    assert denied.status_code == 404


async def test_pdf_receipt_404_for_missing_payments(
    client: AsyncClient, admin_headers
) -> None:
    response = await client.get(
        "/api/v1/payments/9999/receipt.pdf", headers=admin_headers
    )
    assert response.status_code == 404
