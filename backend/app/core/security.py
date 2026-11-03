# ============================================================
# OPSYN SECURITY — app/core/security.py
# bcrypt hashing (direct, no passlib wrapper) + JWT
# ============================================================

from datetime import datetime, timedelta, timezone
from typing import Optional, Any
import jwt                                  # PyJWT (python-jose is unmaintained)
from jwt import PyJWTError as JWTError      # base class of every decode failure
import bcrypt

from app.core.config import settings


# ── Password hashing (direct bcrypt — avoids passlib backend bugs) ──
def hash_password(plain: str) -> str:
    """Hash a password with bcrypt. Truncates to 72 bytes (bcrypt limit)."""
    encoded = plain.encode("utf-8")[:72]
    salt    = bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS)
    return bcrypt.hashpw(encoded, salt).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a password against its bcrypt hash."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8")[:72], hashed.encode("utf-8"))
    except Exception:
        return False


# ── JWT ────────────────────────────────────────────────────────────
def create_access_token(subject: str, extra: Optional[dict[str, Any]] = None) -> str:
    now     = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(subject), **(extra or {}), "iat": now, "exp": expires,
               "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE,
               "type": "access"}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(subject: str, family_id: Optional[str] = None) -> str:
    now     = datetime.now(timezone.utc)
    expires = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {"sub": str(subject), "iat": now, "exp": expires,
               "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE,
               "type": "refresh", "jti": __import__("uuid").uuid4().hex,
               "family_id": family_id or __import__("uuid").uuid4().hex}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    """Raises JWTError if invalid or expired."""
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM],
                      issuer=settings.JWT_ISSUER, audience=settings.JWT_AUDIENCE)


def decode_legacy_token(token: str) -> dict[str, Any]:
    """Signature and expiry only, no issuer/audience: for refresh JWTs minted
    before those claims were introduced. Callers still require the token's
    Redis session record. Raises JWTError if invalid or expired."""
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


def verify_access_token(token: str) -> Optional[dict[str, Any]]:
    """Return payload if valid access token, else None."""
    if not token:
        return None
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            return None
        return payload
    except JWTError:
        return None


def create_invite_token(user_id: str) -> str:
    """One-time 24h invite token for new staff activation links."""
    now     = datetime.now(timezone.utc)
    expires = now + timedelta(hours=24)
    payload = {"sub": str(user_id), "iat": now, "exp": expires,
               "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE,
               "type": "invite"}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


RESET_TOKEN_TTL_MINUTES = 60


def create_reset_token(user_id: str) -> str:
    """One-time password-reset token. Deliberately a separate type from invite
    tokens: /auth/reset-password accepts only this one."""
    now     = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)
    payload = {"sub": str(user_id), "iat": now, "exp": expires,
               "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE,
               "type": "reset", "jti": __import__("uuid").uuid4().hex}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
