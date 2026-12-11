"""HS256 JWT signing and constant-time HMAC verification for CivicPulse-NYC."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from fastapi import Depends, HTTPException, Request, status

from app.config import Settings, get_settings
from app.models import AuthUser, Role


class TokenError(ValueError):
    """Raised when a bearer token is malformed, expired, or fails signature verification."""


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode((segment + padding).encode("ascii"))
    except Exception as exc:
        raise TokenError("Invalid base64url token encoding") from exc


def create_access_token(
    subject: str,
    role: Role,
    secret: str,
    org_id: str = "nyc-nonprofit-coalition",
    ttl_seconds: int = 3600,
    now: int | None = None,
) -> str:
    """Sign a compact HS256 JWT with subject, role, organization, and expiration."""
    issued_at = int(now if now is not None else time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": subject,
        "role": role.value,
        "org_id": org_id,
        "iat": issued_at,
        "exp": issued_at + ttl_seconds,
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def verify_access_token(
    token: str,
    secret: str,
    now: int | None = None,
) -> AuthUser:
    """Verify HS256 JWT signature, algorithm, expiration, and claims."""
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenError("Token must contain header, payload, and signature")

    header_b64, payload_b64, sig_b64 = parts
    try:
        header: dict[str, Any] = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload: dict[str, Any] = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise TokenError("Malformed JWT JSON payload") from exc

    if header.get("alg") != "HS256" or header.get("typ") != "JWT":
        raise TokenError("Unsupported JWT header or algorithm")

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    actual_sig = _b64url_decode(sig_b64)
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise TokenError("Invalid JWT signature")

    current_ts = int(now if now is not None else time.time())
    exp = payload.get("exp")
    if not isinstance(exp, int) or exp <= current_ts:
        raise TokenError("JWT has expired")

    sub = payload.get("sub")
    raw_role = payload.get("role")
    if not sub or not raw_role:
        raise TokenError("JWT missing required subject or role claim")

    try:
        role = Role(raw_role)
    except ValueError as exc:
        raise TokenError(f"Unknown RBAC role: {raw_role!r}") from exc

    return AuthUser(
        sub=str(sub),
        role=role,
        org_id=str(payload.get("org_id", "nyc-public")),
        exp=exp,
    )


def get_current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AuthUser:
    """FastAPI dependency enforcing a valid Bearer JWT."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authorization token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = auth_header[len("Bearer ") :].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty Bearer authorization token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return verify_access_token(token, secret=settings.jwt_secret)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_optional_user(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AuthUser:
    """Allow anonymous requests as public_viewer while validating any supplied Bearer token."""
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return AuthUser(
            sub="anonymous",
            role=Role.PUBLIC_VIEWER,
            org_id="nyc-public",
            exp=int(time.time()) + 300,
        )
    return get_current_user(request, settings=settings)
