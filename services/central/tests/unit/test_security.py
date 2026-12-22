import time
import uuid

import jwt
import pytest

from app.core import security
from app.core.config import Settings


@pytest.fixture
def settings():
    return Settings(_env_file=None, jwt_secret="unit-test-secret-long-enough-for-hs256", access_token_minutes=5)


def test_password_hash_is_argon2_and_verifies():
    stored = security.hash_password("berries-123")
    assert stored.startswith("$argon2id$")
    assert "berries-123" not in stored
    assert security.verify_password("berries-123", stored)
    assert not security.verify_password("wrong-pass", stored)
    assert not security.verify_password("anything", None)  # unknown user
    assert not security.verify_password("anything", "not-a-hash")


def test_access_token_round_trip(settings):
    user_id = uuid.uuid4()
    token, ttl = security.create_access_token(settings, user_id=user_id, role="parent")
    assert ttl == 300
    claims = security.decode_access_token(settings, token)
    assert claims["sub"] == str(user_id) and claims["role"] == "parent" and claims["typ"] == "access"


def test_access_token_rejects_tampering_expiry_and_wrong_type(settings):
    token, _ = security.create_access_token(settings, user_id=uuid.uuid4(), role="parent")
    other = Settings(_env_file=None, jwt_secret="a-different-secret-long-enough-for-hs256")
    with pytest.raises(jwt.PyJWTError):
        security.decode_access_token(other, token)

    secret = settings.jwt_secret.get_secret_value()
    expired = jwt.encode({"sub": "x", "iss": settings.jwt_issuer, "iat": 1, "exp": int(time.time()) - 10, "typ": "access"},
                         secret, algorithm="HS256")
    with pytest.raises(jwt.ExpiredSignatureError):
        security.decode_access_token(settings, expired)

    not_access = jwt.encode({"sub": "x", "iss": settings.jwt_issuer, "iat": int(time.time()),
                             "exp": int(time.time()) + 60, "typ": "refresh"}, secret, algorithm="HS256")
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_access_token(settings, not_access)

    unsigned = jwt.encode({"sub": "x", "iss": settings.jwt_issuer, "iat": 1, "exp": int(time.time()) + 60,
                           "typ": "access"}, None, algorithm="none")
    with pytest.raises(jwt.PyJWTError):
        security.decode_access_token(settings, unsigned)


def test_refresh_tokens_are_random_and_stored_hashed():
    a, b = security.new_refresh_token(), security.new_refresh_token()
    assert a != b and len(a) >= 60
    assert security.hash_token(a) != a and len(security.hash_token(a)) == 64
