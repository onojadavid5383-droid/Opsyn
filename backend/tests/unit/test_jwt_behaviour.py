"""
Token-validation behaviour, independent of the JWT library.

Tokens are assembled here with the standard library alone, so these
expectations pin what app.core.security accepts and rejects no matter which
JWT package implements it. They were recorded against python-jose and must
hold unchanged on its replacement.
"""

import base64
import hashlib
import hmac
import json
import time

import pytest

from app.core.config import settings
from app.core.security import (JWTError, create_access_token, create_refresh_token,
                               decode_legacy_token, decode_token, verify_access_token)

NOW = int(time.time())


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _token(claims: dict, *, key: str | None = None, alg: str = "HS256", sign: bool = True) -> str:
    header = _b64(json.dumps({"alg": alg, "typ": "JWT"}).encode())
    body = _b64(json.dumps(claims).encode())
    signing_input = f"{header}.{body}".encode()
    if not sign:
        return f"{header}.{body}."
    digest = {"HS256": hashlib.sha256, "HS512": hashlib.sha512}[alg]
    sig = hmac.new((key or settings.SECRET_KEY).encode(), signing_input, digest).digest()
    return f"{header}.{body}.{_b64(sig)}"


def _claims(**overrides) -> dict:
    claims = {"sub": "00000000-0000-0000-0000-000000000001", "iat": NOW, "exp": NOW + 600,
              "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE, "type": "access"}
    claims.update(overrides)
    return {k: v for k, v in claims.items() if v is not None}


CASES = {
    # name: (token, decode_token accepts?, decode_legacy_token accepts?)
    "valid access":        (_token(_claims()), True, False),
    "expired":             (_token(_claims(iat=NOW - 1200, exp=NOW - 600)), False, False),
    "wrong audience":      (_token(_claims(aud="someone-else")), False, False),
    "wrong issuer":        (_token(_claims(iss="someone-else")), False, False),
    "no iss/aud (legacy)": (_token(_claims(iss=None, aud=None, type="refresh")), False, True),
    "wrong key":           (_token(_claims(), key="x" * 40), False, False),
    "alg none":            (_token(_claims(), alg="none", sign=False), False, False),
    "wrong algorithm":     (_token(_claims(), alg="HS512"), False, False),
    "garbage":             ("not.a.token", False, False),
    "empty":               ("", False, False),
}


@pytest.mark.parametrize("name", CASES)
def test_decode_token(name):
    token, accepted, _ = CASES[name]
    if accepted:
        assert decode_token(token)["sub"] == "00000000-0000-0000-0000-000000000001"
    else:
        with pytest.raises(JWTError):
            decode_token(token)


@pytest.mark.parametrize("name", CASES)
def test_decode_legacy_token(name):
    token, _, accepted = CASES[name]
    if accepted:
        assert decode_legacy_token(token)["type"] == "refresh"
    else:
        with pytest.raises(JWTError):
            decode_legacy_token(token)


def test_round_trip_and_type_checks():
    access = create_access_token("u1", {"tenant_id": "t1", "role_level": 5})
    claims = decode_token(access)
    assert (claims["sub"], claims["tenant_id"], claims["role_level"]) == ("u1", "t1", 5)
    assert isinstance(claims["exp"], int) and isinstance(claims["iat"], int)
    assert verify_access_token(access)["sub"] == "u1"
    refresh = create_refresh_token("u1")
    assert verify_access_token(refresh) is None          # wrong type
    assert verify_access_token(CASES["expired"][0]) is None
    assert verify_access_token("") is None


def test_tokens_are_hs256_with_three_segments():
    header = json.loads(base64.urlsafe_b64decode(create_access_token("u1").split(".")[0] + "=="))
    assert header["alg"] == "HS256"
