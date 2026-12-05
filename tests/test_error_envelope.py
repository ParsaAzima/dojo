from httpx import AsyncClient


async def test_not_found_error_envelope(client: AsyncClient, admin_headers) -> None:
    response = await client.get("/api/v1/members/9999", headers=admin_headers)
    assert response.status_code == 404
    body = response.json()
    assert body["detail"] == "Member not found"
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"] == "Member not found"


async def test_validation_error_envelope(client: AsyncClient, admin_headers) -> None:
    response = await client.post("/api/v1/members", headers=admin_headers, json={"first_name": ""})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "Request validation failed"
    assert isinstance(body["error"]["details"], list)
    assert body["detail"] == "Request validation failed"


async def test_auth_error_envelope(client: AsyncClient) -> None:
    response = await client.get("/api/v1/members")
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "unauthorized"
    assert body["error"]["message"] == "Could not validate credentials"


async def test_openapi_includes_request_examples(client: AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()
    schemas = spec["components"]["schemas"]

    assert schemas["LoginRequest"]["examples"][0]["email"] == "admin@dojo.example.com"
    assert schemas["MemberCreate"]["examples"][0]["phone"] == "09121234567"
    assert schemas["PlanCreate"]["examples"][0]["duration_days"] == 30
    assert schemas["MembershipCreate"]["examples"][0]["discount_code"] == "SUMMER20"
    assert schemas["ClassSessionCreate"]["examples"][0]["capacity"] == 12
    assert schemas["PaymentCreate"]["examples"][0]["method"] == "cash"
    assert schemas["MemberRead"]["examples"][0]["full_name"] == "Sara Ahmadi"
    assert schemas["PlanRead"]["examples"][0]["price"] == "50.00"
    assert schemas["ClassSessionRead"]["examples"][0]["available_spots"] == 9
