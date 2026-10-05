"""Small dependency-free TOTP implementation for account MFA."""

import base64
import hashlib
import hmac
import secrets
import struct
import time


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def backup_codes(count: int = 8) -> list[str]:
    return [secrets.token_urlsafe(8).replace("-", "").replace("_", "")[:10].upper() for _ in range(count)]


def backup_hash(value: str) -> str:
    return hashlib.sha256(value.strip().upper().encode()).hexdigest()


def code(secret: str, at: int | None = None) -> str:
    counter = int((at or time.time()) // 30)
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 15
    value = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{value:06d}"


def verify(secret: str, value: str, at: int | None = None) -> bool:
    return any(hmac.compare_digest(code(secret, (at or int(time.time())) + step), value) for step in (-30, 0, 30))
