"""Standard building blocks only:

- Passwords: Argon2id via pwdlib (the approach recommended in the FastAPI documentation).
- Access tokens: short-lived signed JWTs (RFC 7519) sent as OAuth 2.0 Bearer tokens (RFC 6750).
- Refresh tokens: random opaque strings, stored only as SHA-256 hashes, rotated on every use;
  re-using an old refresh token revokes the whole token family.
"""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from .config import Settings

_password_hash = PasswordHash.recommended()

# A real hash to verify against when the email is unknown, so both failures take the same time.
_DUMMY_HASH = _password_hash.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    try:
        return _password_hash.verify(password, stored_hash or _DUMMY_HASH) and stored_hash is not None
    except Exception:
        return False


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite gives back naive datetimes; PostgreSQL gives aware ones. Treat both as UTC."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def create_access_token(settings: Settings, *, user_id: uuid.UUID, role: str) -> tuple[str, int]:
    now = utcnow()
    lifetime = timedelta(minutes=settings.access_token_minutes)
    claims = {
        "sub": str(user_id),
        "role": role,
        "iss": settings.jwt_issuer,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
        "jti": uuid.uuid4().hex,
        "typ": "access",
    }
    token = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm)
    return token, int(lifetime.total_seconds())


def decode_access_token(settings: Settings, token: str) -> dict:
    """Raises jwt.PyJWTError when the token is invalid, expired or not an access token."""
    claims = jwt.decode(
        token,
        settings.jwt_secret.get_secret_value(),
        algorithms=[settings.jwt_algorithm],
        issuer=settings.jwt_issuer,
        options={"require": ["exp", "iat", "sub", "iss"]},
    )
    if claims.get("typ") != "access":
        raise jwt.InvalidTokenError("not an access token")
    return claims


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
