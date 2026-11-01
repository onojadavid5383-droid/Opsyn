import pytest
import re
from jose import JWTError, jwt
from fastapi import HTTPException
from starlette.requests import Request

from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token, decode_token
from app.core.infrastructure import AuthMiddleware
from main import app
from app.modules.auth.router import _require_csrf


def test_access_and_refresh_tokens_pin_issuer_audience_and_type():
    access = decode_token(create_access_token("00000000-0000-0000-0000-000000000001"))
    refresh = decode_token(create_refresh_token("00000000-0000-0000-0000-000000000001"))
    assert access["iss"] == settings.JWT_ISSUER
    assert access["aud"] == settings.JWT_AUDIENCE
    assert access["type"] == "access"
    assert refresh["type"] == "refresh"
    assert refresh["jti"] and refresh["family_id"]


def test_token_with_wrong_audience_is_rejected():
    token = jwt.encode({"sub": "user", "aud": "other", "iss": settings.JWT_ISSUER,
                        "type": "access"}, settings.SECRET_KEY,
                       algorithm=settings.ALGORITHM)
    with pytest.raises(JWTError):
        decode_token(token)


def test_refresh_csrf_requires_custom_header_and_allowed_origin():
    def request(headers):
        return Request({"type": "http", "method": "POST", "path": "/api/v1/auth/refresh",
                        "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()],
                        "scheme": "http", "server": ("localhost", 8000),
                        "client": ("127.0.0.1", 12345)})

    _require_csrf(request({"origin": "http://localhost:5173", "x-opsyn-csrf": "1"}))
    with pytest.raises(HTTPException) as error:
        _require_csrf(request({"origin": "http://localhost:5173"}))
    assert error.value.status_code == 403
    with pytest.raises(HTTPException) as error:
        _require_csrf(request({"origin": "https://attacker.example", "x-opsyn-csrf": "1"}))
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_every_non_public_api_route_rejects_anonymous_requests(client):
    checked = set()
    for route in app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/") or path in AuthMiddleware.PUBLIC:
            continue
        path = re.sub(r"\{[^}/]+\}", "00000000-0000-0000-0000-000000000001", path)
        for method in (getattr(route, "methods", set()) or set()) - {"HEAD", "OPTIONS"}:
            target = (method, path)
            if target in checked:
                continue
            checked.add(target)
            response = await client.request(method, path)
            assert response.status_code == 401, f"{method} {path}: {response.status_code}"
            assert response.headers.get("www-authenticate") == "Bearer"
