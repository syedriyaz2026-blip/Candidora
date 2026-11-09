"""Private file storage boundary with encrypted local and S3-compatible backends."""

from datetime import datetime, timezone
from pathlib import Path

from backend.config import settings
from backend.security import decrypt, encrypt


def _path(key: str) -> Path:
    if not key or Path(key).name != key or key in {".", ".."}:
        raise ValueError("Invalid storage key")
    return settings().storage_path / key


def put(key: str, content: bytes) -> None:
    if settings().storage_backend == "s3":
        _client().put_object(
            Bucket=settings().s3_bucket, Key=key, Body=encrypt(content).encode("ascii"), ContentType="text/plain"
        )
        return
    settings().storage_path.mkdir(parents=True, exist_ok=True)
    _path(key).write_text(encrypt(content), encoding="ascii")


def get(key: str) -> bytes:
    if settings().storage_backend == "s3":
        response = _client().get_object(Bucket=settings().s3_bucket, Key=key)
        return decrypt(response["Body"].read().decode("ascii"))
    return decrypt(_path(key).read_text(encoding="ascii"))


def exists(key: str) -> bool:
    if settings().storage_backend == "s3":
        from botocore.exceptions import ClientError

        try:
            _client().head_object(Bucket=settings().s3_bucket, Key=key)
            return True
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise
    return _path(key).is_file()


def remove(key: str) -> None:
    if settings().storage_backend == "s3":
        _client().delete_object(Bucket=settings().s3_bucket, Key=key)
        return
    _path(key).unlink(missing_ok=True)


def list_objects() -> list[dict[str, object]]:
    """Return a provider-neutral inventory without reading object contents.

    The inventory is intentionally read-only.  Local storage is kept flat to
    match the storage-key validation used by ``get``/``put``; S3-compatible
    providers may return arbitrary keys, which the reconciliation layer will
    report as unreadable instead of attempting to claim them.
    """
    if settings().storage_backend == "s3":
        client = _client()
        objects: list[dict[str, object]] = []
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=settings().s3_bucket):
            for item in page.get("Contents", []):
                modified_at = item.get("LastModified")
                objects.append(
                    {
                        "key": item["Key"],
                        "bytes": int(item.get("Size", 0)),
                        "modified_at": modified_at.isoformat() if modified_at else None,
                    }
                )
        return objects

    root = settings().storage_path
    if not root.is_dir():
        return []
    objects = []
    for path in root.iterdir():
        if not path.is_file():
            continue
        stat = path.stat()
        objects.append(
            {
                "key": path.name,
                "bytes": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            }
        )
    return objects


def _client():
    if settings().storage_backend != "s3":
        raise RuntimeError("S3 storage is not enabled")
    try:
        import boto3
    except ImportError as error:
        raise RuntimeError("Install boto3 to use S3-compatible object storage") from error
    return boto3.client(
        "s3",
        region_name=settings().s3_region,
        endpoint_url=settings().s3_endpoint or None,
        aws_access_key_id=settings().s3_access_key or None,
        aws_secret_access_key=settings().s3_secret_key or None,
    )
