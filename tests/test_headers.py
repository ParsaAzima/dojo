from httpx import AsyncClient

from app.core.config import settings


async def test_security_headers_are_present(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "strict-transport-security" not in response.headers


async def test_hsts_is_only_sent_in_production(
    client: AsyncClient, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "env", "production")
    response = await client.get("/health")
    assert (
        response.headers["strict-transport-security"]
        == "max-age=31536000; includeSubDomains"
    )


async def test_error_responses_are_hardened(
    client: AsyncClient, admin_headers
) -> None:
    response = await client.get("/api/v1/members/9999", headers=admin_headers)
    assert response.status_code == 404
    assert response.headers["x-content-type-options"] == "nosniff"
