"""Băm và kiểm tra mật khẩu bằng thư viện chuẩn (PBKDF2-HMAC-SHA256).

Định dạng lưu trong database:
    pbkdf2_sha256$<số vòng lặp>$<salt base64>$<hash base64>
Cần cột users.password đủ rộng (VARCHAR(255), xem migration.sql).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

_ALGORITHM = "pbkdf2_sha256"
_ITERATIONS = 260_000
_SALT_BYTES = 16


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Mật khẩu không được để trống.")
    salt = os.urandom(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return "$".join(
        [
            _ALGORITHM,
            str(_ITERATIONS),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        ]
    )


def is_hashed(stored: str) -> bool:
    return bool(stored) and stored.startswith(_ALGORITHM + "$")


def verify_password(password: str, stored: str) -> bool:
    """Kiểm tra mật khẩu. Hỗ trợ cả mật khẩu cũ lưu dạng rõ để nâng cấp dần."""
    if not stored:
        return False
    if not is_hashed(stored):
        return hmac.compare_digest(password, stored)
    try:
        _, iterations, salt_b64, digest_b64 = stored.split("$", 3)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)
