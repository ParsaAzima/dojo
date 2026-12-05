import sys
import types
from pathlib import Path

import pytest

from app.core.config import settings
from app.services.storage import StorageError, store_image

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


async def test_local_backend_validates_and_writes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(settings, "storage_local_dir", str(tmp_path))
    monkeypatch.setattr(settings, "storage_public_base_url", "/static")
    monkeypatch.setattr(settings, "photo_max_bytes", 1000)

    url = await store_image("members/1", PNG, "image/png")
    assert url.startswith("/static/members/1/")
    assert (tmp_path / url.removeprefix("/static/")).read_bytes() == PNG

    with pytest.raises(StorageError, match="empty"):
        await store_image("members/1", b"", "image/png")
    with pytest.raises(StorageError, match="JPEG"):
        await store_image("members/1", b"data", "text/plain")
    with pytest.raises(StorageError, match="KB"):
        await store_image("members/1", PNG + b"x" * 2000, "image/png")


async def test_unknown_backend_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(settings, "storage_backend", "ftp")
    with pytest.raises(StorageError, match="Unsupported"):
        await store_image("members/1", PNG, "image/png")


async def test_s3_backend_uses_an_endpoint_url(tmp_path: Path, monkeypatch) -> None:
    uploaded: dict = {}

    class FakeClient:
        def put_object(self, **kwargs) -> None:
            uploaded.update(kwargs)

    fake_boto3 = types.SimpleNamespace(client=lambda *args, **kwargs: FakeClient())
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    monkeypatch.setattr(settings, "storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", "dojo-media")
    monkeypatch.setattr(settings, "s3_endpoint_url", "https://minio.local/")
    monkeypatch.setattr(settings, "s3_public_base_url", None)
    monkeypatch.setattr(settings, "photo_max_bytes", 1000)

    url = await store_image("members/2", PNG, "image/png")
    assert url.startswith("https://minio.local/dojo-media/members/2/")
    assert uploaded["Bucket"] == "dojo-media"
    assert uploaded["ContentType"] == "image/png"
    assert uploaded["Body"] == PNG


async def test_s3_backend_requires_a_bucket(monkeypatch) -> None:
    fake_boto3 = types.SimpleNamespace(client=lambda *args, **kwargs: object())
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    monkeypatch.setattr(settings, "storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", None)

    with pytest.raises(StorageError, match="bucket"):
        await store_image("members/3", PNG, "image/png")


async def test_s3_public_base_url_wins(monkeypatch) -> None:
    class FakeClient:
        def put_object(self, **kwargs) -> None:
            return None

    monkeypatch.setitem(
        sys.modules,
        "boto3",
        types.SimpleNamespace(client=lambda *args, **kwargs: FakeClient()),
    )
    monkeypatch.setattr(settings, "storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", "bucket")
    monkeypatch.setattr(settings, "s3_endpoint_url", None)
    monkeypatch.setattr(settings, "s3_public_base_url", "https://cdn.example.com")

    url = await store_image("members/4", PNG, "image/webp")
    assert url.startswith("https://cdn.example.com/members/4/")
    assert url.endswith(".webp")
