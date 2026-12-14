"""API-key authentication. Keys are stored only as keyed hashes."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader

from . import repo
from .deps import get_conn
from .errors import ApiError

KEY_PREFIX = "plg_"

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="Personal API key returned once by POST /v1/users.",
)


def new_api_key() -> str:
    """Generate a random API key (256 bits of entropy)."""
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(api_key: str, pepper: str) -> str:
    """HMAC-SHA256 of the key with a server-side secret, so a stolen database
    alone does not let anyone use or guess the keys."""
    return hmac.new(pepper.encode(), api_key.encode(), hashlib.sha256).hexdigest()


def current_user(
    request: Request,
    api_key: str | None = Depends(api_key_header),
    conn: sqlite3.Connection = Depends(get_conn),
) -> repo.UserRow:
    """Resolve the X-API-Key header to a user or fail with 401."""
    challenge = {"WWW-Authenticate": 'ApiKey header="X-API-Key"'}
    if not api_key:
        raise ApiError(401, "unauthenticated", "Missing X-API-Key header.", headers=challenge)
    pepper = request.app.state.settings.key_pepper
    user = repo.find_user_by_key_hash(conn, hash_api_key(api_key, pepper))
    if user is None:
        raise ApiError(401, "unauthenticated", "Invalid API key.", headers=challenge)
    request.state.user_id = user.id
    return user
