"""Authentication, password hashing, and Bearer token verification utilities."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.database import get_db
from backend.models import AuthToken, User

TOKEN_TTL_HOURS = 24
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32

_bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a plaintext password using scrypt with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    try:
        scheme, salt_hex, hash_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except ValueError:
        return False

    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=len(expected),
    )
    return hmac.compare_digest(derived, expected)


def generate_token() -> str:
    """Generate a cryptographically secure URL-safe Bearer token."""
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    """Compute a SHA-256 hex digest for storing tokens/confirmations safely."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_auth_token(
    db: Session,
    user: User,
    *,
    is_eval: bool = False,
    ttl_hours: int = TOKEN_TTL_HOURS,
) -> str:
    """Create and persist a hashed Bearer token for a user, returning raw token."""
    raw_token = generate_token()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
    db.add(
        AuthToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            is_eval=is_eval,
            expires_at=expires_at,
        )
    )
    return raw_token


def revoke_auth_token(db: Session, raw_token: str) -> None:
    """Revoke only the exact Bearer token identified by its SHA-256 hash."""
    token_row = db.scalar(
        select(AuthToken).where(AuthToken.token_hash == hash_token(raw_token))
    )
    if token_row is not None and token_row.revoked_at is None:
        token_row.revoked_at = datetime.now(timezone.utc)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the authenticated user from a Bearer token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hash = hash_token(credentials.credentials)
    now_utc = datetime.now(timezone.utc)

    stmt = (
        select(AuthToken)
        .options(selectinload(AuthToken.user).selectinload(User.profile))
        .where(AuthToken.token_hash == token_hash)
    )
    token_row = db.scalar(stmt)

    if (
        token_row is None
        or token_row.revoked_at is not None
        or token_row.expires_at <= now_utc
        or token_row.user is None
        or not token_row.user.is_active
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return token_row.user
