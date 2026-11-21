# ============================================================
# OPSYN AUTH MODULE — app/modules/auth/router.py
# Login, refresh token rotation, logout
# ============================================================

from datetime import datetime, timezone
import hashlib
import json
import uuid
from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from pydantic import BaseModel, EmailStr, field_validator

from app.core.database import get_db, get_system_db
from app.core.security import (verify_password, create_access_token, create_refresh_token,
                               decode_token, decode_legacy_token, hash_password, JWTError)
from app.core.config import settings
from app.core.redis_client import redis_pool
from app.dependencies.auth import get_current_user, require_platform_admin
from app.modules.staff.models import User
from app.modules.tenants.provisioning import provision_tenant
from app.modules.audit.service import audit_service

import logging
log = logging.getLogger("opsyn.auth")

router = APIRouter()

REFRESH_COOKIE = "opsyn_refresh"
REFRESH_TTL    = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
ROTATE_REFRESH_LUA = """
local raw = redis.call('GET', KEYS[1])
if not raw then return 0 end
local ok, data = pcall(cjson.decode, raw)
if not ok then
  if redis.call('DEL', KEYS[1]) == 1 then return 2 end
  return 0
end
if data.state == 'used' then
  redis.call('SET', KEYS[2], 'revoked', 'EX', ARGV[1])
  return -1
end
if redis.call('GET', KEYS[2]) == 'revoked' then return -2 end
data.state = 'used'
redis.call('SET', KEYS[1], cjson.encode(data), 'EX', ARGV[1])
return 1
"""
ISSUE_REFRESH_LUA = """
local family = redis.call('GET', KEYS[1])
if family == 'revoked' then return 0 end
if not family then redis.call('SET', KEYS[1], 'active', 'EX', ARGV[1]) end
redis.call('SET', KEYS[2], ARGV[2], 'EX', ARGV[1])
redis.call('SADD', KEYS[3], ARGV[3])
redis.call('EXPIRE', KEYS[3], ARGV[1])
return 1
"""

async def _issue_refresh(user_id: str, request: Request, family_id: str | None = None,
                         issued_at: int | None = None) -> str:
    family_id = family_id or uuid.uuid4().hex
    token = create_refresh_token(user_id, family_id)
    claims = decode_token(token)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    now = int(datetime.now(timezone.utc).timestamp())
    payload = {"user_id": user_id, "jti": claims["jti"], "family_id": family_id,
               "state": "active", "ua": request.headers.get("user-agent", "")[:512],
               "issued_at": issued_at or now, "last_used": now, "expires": claims["exp"]}
    client = redis_pool.client
    issued = await client.eval(ISSUE_REFRESH_LUA, 3,
        f"session-family:{family_id}", f"refresh:{token_hash}", f"user-families:{user_id}",
        REFRESH_TTL, json.dumps(payload), family_id)
    if not issued:
        raise HTTPException(status_code=401, detail="Refresh session revoked.")
    return token

async def _consume_refresh(token: str, user_agent: str, legacy_issued_at: int,
                           db: AsyncSession) -> tuple[str, str, int] | None:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    client = redis_pool.client
    # Existing deployments stored only user_id. Consume and migrate those
    # cookies on their next refresh without forcing a global sign-out.
    raw = await client.get(f"refresh:{token_hash}")
    if not raw:
        return None
    if not str(raw).startswith("{"):
        family_id = uuid.uuid4().hex
        removed = await client.eval(
            "local raw = redis.call('GET', KEYS[1]); "
            "if raw ~= ARGV[1] then return 0 end; "
            "redis.call('SET', KEYS[1], cjson.encode({state='used', user_id=raw, family_id=ARGV[2], legacy=true}), 'EX', ARGV[3]); "
            "return 1",
            1, f"refresh:{token_hash}", raw, family_id, REFRESH_TTL)
        if not removed:
            return None
        if int(datetime.now(timezone.utc).timestamp()) - legacy_issued_at > settings.SESSION_ABSOLUTE_TIMEOUT_DAYS * 86400:
            await client.setex(f"session-family:{family_id}", REFRESH_TTL, "revoked")
            return None
        return str(raw), family_id, legacy_issued_at
    record = json.loads(raw)
    status = await client.eval(ROTATE_REFRESH_LUA, 2, f"refresh:{token_hash}",
                               f"session-family:{record['family_id']}", REFRESH_TTL)
    if status == -1:
        await redis_pool.client.setex(f"session-family:{record['family_id']}", REFRESH_TTL, "revoked")
        log.warning("auth.refresh_reuse", extra={"family_id": record["family_id"]})
        try:
            # audit_logs.tenant_id is NOT NULL: take it from the user (as login does). A savepoint keeps a failed
            # audit write from leaving the request's session unusable.
            uid = uuid.UUID(record["user_id"])
            tid = (await db.execute(select(User.tenant_id).where(User.id == uid))).scalar_one_or_none()
            async with db.begin_nested():
                await audit_service.log(db, uid, "auth.refresh_reuse",
                                        "session_family", after_state={"family_id": record["family_id"]},
                                        user_agent=user_agent[:512], tenant_id=tid)
        except Exception:
            log.exception("audit_log_write_failed")
        return None
    if status != 1:
        return None
    now = int(datetime.now(timezone.utc).timestamp())
    reason = None
    if now - int(record["last_used"]) > settings.SESSION_IDLE_TIMEOUT_MINUTES * 60:
        reason = "idle_timeout"
    elif now - int(record["issued_at"]) > settings.SESSION_ABSOLUTE_TIMEOUT_DAYS * 86400:
        reason = "absolute_timeout"
    elif record.get("ua", "") != user_agent[:512]:
        reason = "user_agent_changed"
    if reason:
        await client.setex(f"session-family:{record['family_id']}", REFRESH_TTL, "revoked")
        log.warning("auth.session_revoked", extra={"family_id": record["family_id"], "reason": reason})
        return None
    record["last_used"] = now
    return record["user_id"], record["family_id"], int(record["issued_at"])

def _require_csrf(request: Request) -> None:
    origin = request.headers.get("origin")
    if request.headers.get("x-opsyn-csrf") != "1" or origin not in settings.ALLOWED_ORIGINS:
        log.warning("auth.csrf_denied", extra={"path": request.url.path, "origin": origin})
        raise HTTPException(status_code=403, detail="CSRF validation failed.")

def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(REFRESH_COOKIE, token, httponly=True, secure=True,
                        samesite="lax", max_age=REFRESH_TTL, path="/api/v1/auth")

async def _limit_token_redemption(request: Request, action: str) -> None:
    """Per-IP budget for redeeming invite/reset tokens, counted before the token
    is even decoded so guessing costs the same as a real attempt."""
    ip = request.client.host if request.client else "unknown"
    key = f"auth-{action}:" + hashlib.sha256(ip.encode()).hexdigest()
    # Increment and expiry must succeed together: a worker interruption between
    # INCR and EXPIRE would otherwise leave an IP blocked indefinitely.
    attempts = await redis_pool.client.eval(
        "local n = redis.call('INCR', KEYS[1]); "
        "if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end; return n",
        1, key, settings.TOKEN_REDEEM_RATE_LIMIT_WINDOW,
    )
    if attempts > settings.TOKEN_REDEEM_RATE_LIMIT_ATTEMPTS:
        log.warning("auth.token_redeem_limited", extra={"action": action, "ip": ip})
        raise HTTPException(status_code=429, detail="Too many attempts. Try again later.",
                            headers={"Retry-After": str(settings.TOKEN_REDEEM_RATE_LIMIT_WINDOW)})


async def _consume_one_time_token(token: str, expires_at: int, db: AsyncSession) -> bool:
    """Mark an invite/reset token used; False if it already was.

    Keyed on the token's hash rather than a jti so invites issued before jtis
    existed are single-use too. The marker is a row in auth_token_redemptions,
    written in the same transaction as the password change: if anything later
    in the request fails, the rollback leaves the link usable. Concurrent
    redemptions serialise on the primary key -- one inserts, the other gets the
    conflict once the first commits.

    Redis is only read: markers written there before migration 0109 still count
    as used. Writing a new Redis marker here would burn the link even when the
    request then rolls back.
    """
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    if await redis_pool.client.exists("one-time-token:" + token_hash):
        return False
    result = await db.execute(text(
        "INSERT INTO auth_token_redemptions (token_hash, expires_at) "
        "VALUES (:hash, :expires) ON CONFLICT (token_hash) DO NOTHING RETURNING token_hash"
    ), {"hash": token_hash, "expires": datetime.fromtimestamp(int(expires_at), timezone.utc)})
    return result.scalar_one_or_none() is not None


async def _revoke_user_sessions(user_id: str) -> None:
    client = redis_pool.client
    families = await client.smembers(f"user-families:{user_id}")
    pipe = client.pipeline()
    for family_id in families:
        pipe.setex(f"session-family:{family_id}", REFRESH_TTL, "revoked")
    pipe.delete(f"user-families:{user_id}")
    await pipe.execute()


# ── Schemas ───────────────────────────────────────────────────
class LoginRequest(BaseModel):
    email:    EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type:   str = "bearer"
    expires_in:   int = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60


# ── Endpoints ─────────────────────────────────────────────────
@router.post("/login", response_model=dict)
async def login(
    payload:  LoginRequest,
    response: Response,
    request:  Request,
    db:       AsyncSession = Depends(get_system_db),
):
    import hashlib
    ip = request.client.host if request.client else "unknown"
    login_key = "auth-login:" + hashlib.sha256(f"{ip}:{payload.email.lower()}".encode()).hexdigest()
    attempts = await redis_pool.client.incr(login_key)
    if attempts == 1:
        await redis_pool.client.expire(login_key, settings.LOGIN_RATE_LIMIT_WINDOW)
    if attempts > settings.LOGIN_RATE_LIMIT_ATTEMPTS:
        log.warning("auth.login_locked", extra={"ip": ip})
        raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.",
                            headers={"Retry-After": str(settings.LOGIN_RATE_LIMIT_WINDOW)})
    # Load user (explicitly join-load role so we can read role.name/level)
    from sqlalchemy.orm import joinedload as _jl
    user = (await db.execute(
        select(User)
        .where(User.email == payload.email)
        .options(_jl(User.role))
    )).scalar_one_or_none()

    if not user or not verify_password(payload.password, user.password_hash):
        log.warning("auth.login_denied", extra={"ip": ip})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if getattr(user, "is_deleted", False):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact your administrator.",
        )

    await redis_pool.client.delete(login_key)

    # Build token extra claims — tenant_id included for TenantMiddleware
    extra = {
        "role":       user.role.name,
        "role_level": user.role.level,
        "username":   user.username,
        "tenant_id":  str(user.tenant_id) if hasattr(user, "tenant_id") and user.tenant_id else None,
    }

    access_token   = create_access_token(str(user.id), extra)
    refresh_token = await _issue_refresh(str(user.id), request)

    # Set httpOnly cookie for refresh token
    _set_refresh_cookie(response, refresh_token)

    # Update last login
    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()

    # Audit
    try:
        await audit_service.log(db, user.id, "auth.login", "user", user.id,
                                 after_state={"ip": request.client.host if request.client else "unknown"},
                                 tenant_id=user.tenant_id)
    except Exception:
        # Audit writes are a security control -- never fail the request
        # over one, but never lose it silently either.
        log.exception("audit_log_write_failed")

    return {
        "success": True,
        "data": {
            "access_token": access_token,
            "token_type":   "bearer",
            "expires_in":   settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "user": {
                "id":         str(user.id),
                "username":   user.username,
                "email":      user.email,
                "role":       {"id": str(user.role.id), "name": user.role.name, "level": user.role.level},
                "role_level": user.role.level,
                "is_active":  user.is_active,
            }
        }
    }


@router.post("/refresh", response_model=dict)
async def refresh_token(request: Request, response: Response, db: AsyncSession = Depends(get_system_db)):
    _require_csrf(request)
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        log.warning("auth.refresh_denied", extra={"reason": "missing_cookie"})
        raise HTTPException(status_code=401, detail="No refresh token.")

    try:
        try:
            payload = decode_token(token)
        except JWTError:
            # Transitional decode for refresh JWTs minted before issuer/audience
            # claims were introduced. Redis membership is still required below.
            payload = decode_legacy_token(token)
        if payload.get("type") != "refresh":
            raise ValueError("Not a refresh token")
        user_id = payload["sub"]
    except (JWTError, ValueError):
        log.warning("auth.refresh_denied", extra={"reason": "invalid_token"})
        raise HTTPException(status_code=401, detail="Invalid refresh token.")

    consumed = await _consume_refresh(token, request.headers.get("user-agent", ""),
                                      int(payload.get("iat", 0)), db)
    if not consumed:
        log.warning("auth.refresh_denied", extra={"reason": "revoked_or_expired"})
        raise HTTPException(status_code=401, detail="Refresh token revoked or expired.")
    consumed_user_id, family_id, issued_at = consumed
    if consumed_user_id != str(user_id):
        log.warning("auth.refresh_denied", extra={"reason": "subject_mismatch"})
        raise HTTPException(status_code=401, detail="Invalid refresh session.")

    # Refresh requests run outside the login path, so eagerly load the role
    # before building the access-token claims. Accessing a lazy relationship
    # here can trigger async IO from ordinary attribute access and fail the
    # refresh with a 500 once the 15-minute access token expires.
    from sqlalchemy.orm import joinedload
    user = (await db.execute(
        select(User).where(User.id == user_id).options(joinedload(User.role))
    )).scalar_one_or_none()
    if not user or not user.is_active:
        await redis_pool.client.setex(f"session-family:{family_id}", REFRESH_TTL, "revoked")
        log.warning("auth.refresh_denied", extra={"user_id": str(user_id), "reason": "inactive_account"})
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    log.info("auth.refresh", extra={"user_id": str(user.id), "family_id": family_id})

    extra = {
        "role": user.role.name, "role_level": user.role.level, "username": user.username,
        "tenant_id": str(user.tenant_id) if hasattr(user, "tenant_id") and user.tenant_id else None,
    }
    new_access  = create_access_token(str(user.id), extra)
    new_refresh = await _issue_refresh(str(user.id), request, family_id, issued_at)

    _set_refresh_cookie(response, new_refresh)

    return {"success": True, "data": {"access_token": new_access, "token_type": "bearer",
                                       "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60}}


class ActivateRequest(BaseModel):
    token:    str
    password: str


class ResetRequest(BaseModel):
    token:        str
    new_password: str


@router.post("/activate", response_model=dict)
async def activate_account(
    body:     ActivateRequest,
    request:  Request,
    response: Response,
    db:       AsyncSession = Depends(get_system_db),
):
    """
    Redeem a one-time invite token and set the account password.
    On success the account is activated and a session token is returned.
    """
    await _limit_token_redemption(request, "activate")

    # Validate invite token
    try:
        payload = decode_token(body.token)
        if payload.get("type") != "invite":
            raise ValueError("Not an invite token")
        user_id = payload["sub"]
    except (JWTError, ValueError, Exception):
        raise HTTPException(status_code=401, detail="Invalid or expired activation token.")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if getattr(user, "is_deleted", False):
        # A deleted account is inactive too; without this an outstanding invite
        # would bring it back.
        raise HTTPException(status_code=401, detail="Invalid or expired activation token.")
    if user.is_active:
        raise HTTPException(status_code=409, detail="Account is already activated.")

    if len(body.password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters.")

    # Consumed only once every check has passed, so a rejected password does
    # not burn the link.
    if not await _consume_one_time_token(body.token, payload["exp"], db):
        raise HTTPException(status_code=401, detail="This activation link has already been used.")

    user.password_hash = hash_password(body.password)
    user.is_active     = True
    user.last_login_at = datetime.now(timezone.utc)

    extra = {
        "role":       user.role.name,
        "role_level": user.role.level,
        "username":   user.username,
        "tenant_id":  str(user.tenant_id) if user.tenant_id else None,
    }
    access_token  = create_access_token(str(user.id), extra)
    refresh_token = await _issue_refresh(str(user.id), request)

    _set_refresh_cookie(response, refresh_token)

    try:
        await audit_service.log(db, user.id, "auth.account_activated", "user", user.id,
                                 after_state={"ip": request.client.host if request.client else "unknown"},
                                 tenant_id=user.tenant_id)
    except Exception:
        # Audit writes are a security control -- never fail the request
        # over one, but never lose it silently either.
        log.exception("audit_log_write_failed")

    return {
        "success": True,
        "data": {
            "access_token": access_token,
            "token_type":   "bearer",
            "expires_in":   settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "user": {
                "id":         str(user.id),
                "username":   user.username,
                "email":      user.email,
                "role":       {"id": str(user.role.id), "name": user.role.name, "level": user.role.level},
                "role_level": user.role.level,
                "is_active":  True,
            }
        }
    }


@router.post("/reset-password", response_model=dict)
async def reset_password_with_token(
    body:    ResetRequest,
    request: Request,
    db:      AsyncSession = Depends(get_system_db),
):
    """
    Reset a password with a one-time reset token (create_reset_token).

    Invite tokens are refused: they used to be accepted here, which let anyone
    holding an invite link reset that account's password -- repeatedly, and
    even after it was activated.
    """
    await _limit_token_redemption(request, "reset")

    try:
        payload = decode_token(body.token)
        if payload.get("type") != "reset":
            raise ValueError
        user_id = payload["sub"]
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired reset token.")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user or getattr(user, "is_deleted", False):
        raise HTTPException(status_code=401, detail="Invalid or expired reset token.")
    if len(body.new_password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters.")

    if not await _consume_one_time_token(body.token, payload["exp"], db):
        raise HTTPException(status_code=401, detail="This reset link has already been used.")

    user.password_hash = hash_password(body.new_password)
    await _revoke_user_sessions(str(user.id))
    return {"success": True, "message": "Password reset successfully."}


class RegisterTenantRequest(BaseModel):
    org_name:       str
    slug:           str
    first_name:     str
    last_name:      str
    email:          EmailStr
    password:       str

    @field_validator("slug")
    @classmethod
    def slug_format(cls, v: str) -> str:
        import re
        v = v.lower().strip()
        if not re.match(r'^[a-z0-9][a-z0-9\-]{2,79}$', v):
            raise ValueError("Slug must be 3-80 lowercase alphanumeric chars or hyphens.")
        return v

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters.")
        return v


@router.post("/register-tenant", status_code=201, response_model=dict,
             dependencies=[Depends(require_platform_admin)])
async def register_tenant(
    payload: RegisterTenantRequest,
    db:      AsyncSession = Depends(get_system_db),
):
    """
    Platform administrator tenant provisioning: organisation, roles/departments
    template, and its first Admin.

    Returns the new tenant and admin only -- no tokens and no refresh cookie.
    It used to sign the caller in as the new admin, so a platform admin
    provisioning from a browser silently lost their own session and held
    another organisation's. The new admin signs in with their own password.
    """
    created = await provision_tenant(
        db, org_name=payload.org_name, slug=payload.slug,
        first_name=payload.first_name, last_name=payload.last_name,
        email=payload.email, password=payload.password,
    )
    await db.commit()
    tenant, admin = created.tenant, created.admin
    return {
        "success": True,
        "data": {
            "tenant": {"id": str(tenant.id), "name": tenant.name, "slug": tenant.slug},
            "user": {"id": str(admin.id), "username": admin.username,
                     "email": admin.email, "role": "Admin"},
        },
    }


@router.post("/logout")
async def logout(response: Response, request: Request, caller: User = Depends(get_current_user),
                 db: AsyncSession = Depends(get_db)):
    _require_csrf(request)
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        try:
            payload = decode_token(token)
        except JWTError:
            try:
                payload = decode_legacy_token(token)
            except JWTError:
                payload = {}
        if payload.get("family_id"):
            await redis_pool.client.setex(f"session-family:{payload['family_id']}", REFRESH_TTL, "revoked")
        else:
            rh = hashlib.sha256(token.encode()).hexdigest()
            await redis_pool.client.delete(f"refresh:{rh}")
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
    try:
        await audit_service.log(db, caller.id, "auth.logout", "user", caller.id,
                                 tenant_id=caller.tenant_id)
    except Exception:
        # Audit writes are a security control -- never fail the request
        # over one, but never lose it silently either.
        log.exception("audit_log_write_failed")
    return {"success": True, "message": "Logged out successfully."}


@router.post("/logout-all")
async def logout_all(request: Request, response: Response, caller: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)):
    _require_csrf(request)
    families = await redis_pool.client.smembers(f"user-families:{caller.id}")
    pipe = redis_pool.client.pipeline()
    for family_id in families:
        pipe.setex(f"session-family:{family_id}", REFRESH_TTL, "revoked")
    pipe.delete(f"user-families:{caller.id}")
    await pipe.execute()
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth", secure=True,
                           httponly=True, samesite="lax")
    try:
        await audit_service.log(db, caller.id, "auth.logout_all", "user", caller.id,
                                tenant_id=caller.tenant_id)
    except Exception:
        log.exception("audit_log_write_failed")
    return {"success": True, "message": "All sessions revoked."}


@router.get("/me")
async def auth_me(caller: User = Depends(get_current_user)):
    return {"success": True, "data": {"user": {
        "id": str(caller.id), "username": caller.username, "email": caller.email,
        "role": {"id": str(caller.role.id), "name": caller.role.name,
                 "level": caller.role.level, "is_system_role": caller.role.is_system_role},
        "role_level": caller.role.level, "is_active": caller.is_active,
        "tenant_id": str(caller.tenant_id) if caller.tenant_id else None,
    }, "session_idle_timeout_minutes": settings.SESSION_IDLE_TIMEOUT_MINUTES}}
