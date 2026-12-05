from pathlib import Path

from httpx import AsyncClient

from app.core.config import settings

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def test_upload_and_remove_member_photo(
    client: AsyncClient, admin_headers, member: dict, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "storage_local_dir", str(tmp_path))
    monkeypatch.setattr(settings, "storage_backend", "local")

    uploaded = await client.post(
        f"/api/v1/members/{member['id']}/photo",
        headers=admin_headers,
        files={"file": ("avatar.png", PNG_BYTES, "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["photo_url"]
    assert url.startswith(f"/media/members/{member['id']}/")
    assert url.endswith(".png")

    key = url.removeprefix("/media/")
    assert (tmp_path / key).read_bytes() == PNG_BYTES

    detail = await client.get(
        f"/api/v1/members/{member['id']}", headers=admin_headers
    )
    assert detail.json()["photo_url"] == url

    removed = await client.delete(
        f"/api/v1/members/{member['id']}/photo", headers=admin_headers
    )
    assert removed.status_code == 200
    assert removed.json()["photo_url"] is None


async def test_upload_rejects_non_images_and_oversized_files(
    client: AsyncClient, admin_headers, member: dict, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "storage_local_dir", str(tmp_path))
    monkeypatch.setattr(settings, "photo_max_bytes", 100)

    wrong_type = await client.post(
        f"/api/v1/members/{member['id']}/photo",
        headers=admin_headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert wrong_type.status_code == 400
    assert "jpeg" in wrong_type.json()["detail"].lower()

    too_big = PNG_BYTES + b"\x00" * 200
    oversized = await client.post(
        f"/api/v1/members/{member['id']}/photo",
        headers=admin_headers,
        files={"file": ("big.png", too_big, "image/png")},
    )
    assert oversized.status_code == 400
    assert "kb" in oversized.json()["detail"].lower()
    assert not list(tmp_path.rglob("*.png"))
