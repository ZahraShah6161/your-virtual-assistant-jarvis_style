from __future__ import annotations

import os
from functools import lru_cache
from typing import Annotated, cast

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError, PyJWKClientError
from pydantic import BaseModel

_bearer = HTTPBearer(auto_error=False)


class AuthUser(BaseModel):
    id: str
    email: str


class AuthConfigError(Exception):
    pass


class InvalidBearerToken(Exception):
    pass


def _supabase_url() -> str:
    raw = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    if not raw:
        raise AuthConfigError("SUPABASE_URL is not set")
    return raw


@lru_cache(maxsize=4)
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(f"{url}/auth/v1/.well-known/jwks.json", cache_keys=True)


def _claims(token: str) -> dict[str, object]:
    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise InvalidBearerToken from exc

    algorithm = header.get("alg")
    if not isinstance(algorithm, str):
        raise InvalidBearerToken

    url = _supabase_url()
    issuer = f"{url}/auth/v1"
    try:
        if algorithm == "HS256":
            secret = os.getenv("SUPABASE_JWT_SECRET", "").strip()
            if not secret:
                raise AuthConfigError("SUPABASE_JWT_SECRET is not set")
            payload = jwt.decode(
                token,
                secret,
                algorithms=["HS256"],
                audience="authenticated",
                issuer=issuer,
            )
        elif algorithm in {"ES256", "RS256"}:
            signing_key = _jwks_client(url).get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=[algorithm],
                audience="authenticated",
                issuer=issuer,
            )
        else:
            raise InvalidBearerToken
    except (InvalidTokenError, PyJWKClientError) as exc:
        raise InvalidBearerToken from exc

    if not isinstance(payload, dict):
        raise InvalidBearerToken
    return cast(dict[str, object], payload)


def _user_from_claims(claims: dict[str, object]) -> AuthUser:
    if claims.get("role") != "authenticated":
        raise InvalidBearerToken
    subject = claims.get("sub")
    email = claims.get("email")
    if not isinstance(subject, str) or subject == "":
        raise InvalidBearerToken
    if not isinstance(email, str) or email == "":
        raise InvalidBearerToken
    return AuthUser(id=subject, email=email)


def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthUser:
    cached = getattr(request.state, "auth_user", None)
    if isinstance(cached, AuthUser):
        return cached

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
        )
    token = credentials.credentials.strip()
    if token == "":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
        )

    try:
        user = _user_from_claims(_claims(token))
    except AuthConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Auth is not configured",
        ) from exc
    except InvalidBearerToken as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token",
        ) from exc

    request.state.auth_user = user
    return user
