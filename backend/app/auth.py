from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import firebase_admin
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth as fb_auth
from firebase_admin import credentials
from firebase_admin import exceptions as fb_exceptions

from .ratelimit import client_ip, limit_authenticated, limiter

logger = logging.getLogger("urbanair.auth")
_bearer = HTTPBearer(auto_error=False)
_init_error: str | None = None


@dataclass(frozen=True)
class AuthUser:
    uid: str
    email: str | None = None


def _ensure_firebase_app() -> None:
    global _init_error
    if firebase_admin._apps:
        return

    creds_json = os.getenv("FIREBASE_CREDENTIALS_JSON", "").strip()
    sa_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH", "").strip()
    project_id = os.getenv("FIREBASE_PROJECT_ID", "").strip()

    try:
        if creds_json:
            info = json.loads(creds_json)
            if isinstance(info, dict) and isinstance(info.get("private_key"), str):
                info["private_key"] = info["private_key"].replace("\\n", "\n")
            cred = credentials.Certificate(info)
            options = {"projectId": project_id} if project_id else None
            firebase_admin.initialize_app(cred, options=options)
            _init_error = None
            return

        if sa_path:
            path = Path(sa_path)
            if not path.is_file():
                _init_error = f"FIREBASE_SERVICE_ACCOUNT_PATH not found: {sa_path}"
                logger.warning(_init_error)
                return
            cred = credentials.Certificate(str(path))
            options = {"projectId": project_id} if project_id else None
            firebase_admin.initialize_app(cred, options=options)
            _init_error = None
            return

        if os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip():
            firebase_admin.initialize_app(
                options={"projectId": project_id} if project_id else None
            )
            _init_error = None
            return

        if project_id:
            firebase_admin.initialize_app(options={"projectId": project_id})
            _init_error = None
            return

        _init_error = "Firebase Auth is not configured on server."
        logger.warning(_init_error)
    except (ValueError, OSError, json.JSONDecodeError):
        _init_error = "Firebase initialization failed."
        logger.exception("Firebase initialization failed")


def is_firebase_configured() -> bool:
    _ensure_firebase_app()
    return bool(firebase_admin._apps)


def _token_bucket_key(ip: str, token: str | None) -> str:
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()[:12] if token else "anon"
    return f"authfail:{ip}:{digest}"


async def get_current_user(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
) -> AuthUser:
    ip = client_ip(request)
    raw_token = creds.credentials if creds else None
    ip_key = f"authfail_ip:{ip}"
    acct_key = _token_bucket_key(ip, raw_token)

    limiter.check_auth_backoff(ip_key)
    limiter.check_auth_backoff(acct_key)

    _ensure_firebase_app()
    if not firebase_admin._apps:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is unavailable.",
        )

    if creds is None or creds.scheme.lower() != "bearer" or not raw_token:
        limiter.record_auth_failure(ip_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    try:
        decoded = fb_auth.verify_id_token(raw_token)
    except (ValueError, TypeError, fb_exceptions.FirebaseError):
        logger.warning("Firebase ID token verification failed for ip=%s", ip)
        limiter.record_auth_failure(ip_key)
        limiter.record_auth_failure(acct_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials.",
        ) from None

    uid = decoded.get("uid")
    if not uid:
        limiter.record_auth_failure(ip_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    limiter.clear_auth_failures(ip_key)
    limiter.clear_auth_failures(acct_key)
    limit_authenticated(request, uid)
    return AuthUser(uid=uid, email=decoded.get("email"))
