"""Private file storage boundary for local development and future object stores."""

from pathlib import Path

from backend.config import settings
from backend.security import decrypt, encrypt


def _path(key: str) -> Path:
    if not key or Path(key).name != key or key in {".", ".."}:
        raise ValueError("Invalid storage key")
    return settings().storage_path / key


def put(key: str, content: bytes) -> None:
    settings().storage_path.mkdir(parents=True, exist_ok=True)
    _path(key).write_text(encrypt(content), encoding="ascii")


def get(key: str) -> bytes:
    return decrypt(_path(key).read_text(encoding="ascii"))


def exists(key: str) -> bool:
    return _path(key).is_file()


def remove(key: str) -> None:
    _path(key).unlink(missing_ok=True)
