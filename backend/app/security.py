"""パスワードとセッションのトークン（N-07、AC-01-5、07-api-ipo.md 冒頭の認証）。"""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except VerificationError, InvalidHashError:
        return False


# 照合に時間をかけて、ユーザー名が無いときと見分けにくくする（R-01-3）
DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


def new_session_token() -> str:
    """Cookie `session` に入れるランダムなトークン。"""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """T-02.token_hash。トークンは十分にランダムなので SHA-256 で足りる。"""
    return hashlib.sha256(token.encode()).hexdigest()
