import asyncio
import uuid
from pathlib import Path

from app.core.config import settings

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


class StorageError(Exception):
    """The file cannot be stored (HTTP 400)."""


def _local_root() -> Path:
    return Path(settings.storage_local_dir).resolve()


def _write_local(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _put_s3(key: str, data: bytes, content_type: str) -> str:
    try:
        import boto3
    except ImportError as exc:  # optional extra
        raise StorageError(
            "The S3 storage backend requires the optional 'boto3' package"
        ) from exc

    if not settings.s3_bucket:
        raise StorageError("No S3 bucket is configured")

    client = boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
    )
    client.put_object(
        Bucket=settings.s3_bucket, Key=key, Body=data, ContentType=content_type
    )

    if settings.s3_public_base_url:
        base = settings.s3_public_base_url.rstrip("/")
    elif settings.s3_endpoint_url:
        base = f"{settings.s3_endpoint_url.rstrip('/')}/{settings.s3_bucket}"
    else:
        base = f"https://{settings.s3_bucket}.s3.{settings.s3_region}.amazonaws.com"
    return f"{base}/{key}"


async def store_image(key_prefix: str, data: bytes, content_type: str | None) -> str:
    """Validate an uploaded image and return its public URL."""
    if not data:
        raise StorageError("The uploaded file is empty")
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise StorageError("Only JPEG, PNG or WebP images are supported")
    if len(data) > settings.photo_max_bytes:
        raise StorageError(
            f"Images must be {settings.photo_max_bytes // 1000} KB or smaller"
        )

    key = f"{key_prefix}/{uuid.uuid4().hex}{ALLOWED_IMAGE_TYPES[content_type]}"
    if settings.storage_backend == "local":
        await asyncio.to_thread(_write_local, _local_root() / key, data)
        base = settings.storage_public_base_url.rstrip("/")
        return f"{base}/{key}"
    if settings.storage_backend == "s3":
        return await asyncio.to_thread(_put_s3, key, data, content_type)
    raise StorageError(f"Unsupported storage backend: {settings.storage_backend}")
