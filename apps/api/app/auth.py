"""Who is calling? Verifies Supabase sign-in tokens.

ATELIER_AUTH_MODE=supabase (default): every request needs "Authorization: Bearer <token>".
ATELIER_AUTH_MODE=dev: no sign-in, everyone is one local user. For your laptop only, never deploy it.
"""

import logging
import os
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Header, HTTPException

log = logging.getLogger("atelier.auth")


@dataclass(frozen=True)
class User:
    """`id` is whose data this request works on. For a team member that is the studio owner's id, so designs, plans,
    credits and studio settings are shared. `member_id` is the person's own id (empty when not acting for a team)."""
    id: str
    email: str
    member_id: str = ""

    @property
    def own_id(self) -> str:
        return self.member_id or self.id


DEV_USER = User(id="local-dev", email="dev@localhost")


def auth_mode() -> str:
    return os.getenv("ATELIER_AUTH_MODE", "supabase").strip().lower()


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient | None:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    return jwt.PyJWKClient(f"{url}/auth/v1/.well-known/jwks.json") if url else None


def decode_token(token: str) -> dict:
    """Supabase signs with a shared secret (HS256, older projects) or a key pair (newer ones)."""
    alg = jwt.get_unverified_header(token).get("alg")
    if alg == "HS256":
        secret = os.getenv("SUPABASE_JWT_SECRET", "")
        if not secret:
            raise jwt.InvalidTokenError("SUPABASE_JWT_SECRET is not set")
        return jwt.decode(token, secret, algorithms=["HS256"], audience="authenticated")
    client = _jwks_client()
    if client is None:
        raise jwt.InvalidTokenError("SUPABASE_URL is not set")
    key = client.get_signing_key_from_jwt(token).key
    return jwt.decode(token, key, algorithms=["RS256", "ES256"], audience="authenticated")


def current_user(authorization: str | None = Header(default=None)) -> User:
    if auth_mode() == "dev":
        return DEV_USER
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Please sign in.")
    try:
        claims = decode_token(authorization.split(" ", 1)[1].strip())
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        log.info("Rejected token: %s", exc)
        raise HTTPException(401, "Your session has ended. Please sign in again.") from exc
    return User(id=str(claims["sub"]), email=str(claims.get("email") or ""))
