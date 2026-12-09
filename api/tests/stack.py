from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from uuid import uuid4

REPO_ROOT = Path(__file__).resolve().parents[2]


class StackError(RuntimeError):
    """The local Supabase stack could not be used."""


@dataclass(frozen=True)
class Stack:
    api_url: str
    anon_key: str
    service_role_key: str
    jwt_secret: str | None

    def apply_api_env(self) -> None:
        os.environ["SUPABASE_URL"] = self.api_url
        if self.jwt_secret:
            os.environ["SUPABASE_JWT_SECRET"] = self.jwt_secret
        else:
            os.environ.pop("SUPABASE_JWT_SECRET", None)


@dataclass(frozen=True)
class SignedInUser:
    id: str
    email: str
    access_token: str
    display_name: str


def _parse_env(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, raw = line.split("=", 1)
        value = raw.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        values[key.strip()] = value
    return values


def _first(values: dict[str, str], names: tuple[str, ...]) -> str | None:
    for name in names:
        found = values.get(name, "").strip()
        if found:
            return found
    return None


def load_stack() -> Stack:
    result = subprocess.run(
        ["supabase", "status", "-o", "env", "--workdir", str(REPO_ROOT)],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        detail = (
            result.stderr.strip() or result.stdout.strip() or "supabase status failed"
        )
        raise StackError(
            "Local Supabase is not running. From the repo root run `supabase start`. "
            f"({detail})"
        )

    values = _parse_env(result.stdout)
    api_url = _first(values, ("API_URL", "SUPABASE_URL"))
    anon_key = _first(
        values,
        (
            "ANON_KEY",
            "PUBLISHABLE_KEY",
            "SUPABASE_ANON_KEY",
            "SUPABASE_PUBLISHABLE_KEY",
        ),
    )
    service_role_key = _first(
        values,
        ("SERVICE_ROLE_KEY", "SECRET_KEY", "SUPABASE_SERVICE_ROLE_KEY"),
    )
    if api_url is None or anon_key is None or service_role_key is None:
        raise StackError(
            "supabase status did not include the API URL, anon key, "
            "and service role key. "
            f"Names present: {', '.join(sorted(values))}."
        )
    return Stack(
        api_url=api_url.rstrip("/"),
        anon_key=anon_key,
        service_role_key=service_role_key,
        jwt_secret=_first(values, ("JWT_SECRET", "SUPABASE_JWT_SECRET")),
    )


def _request(
    method: str,
    url: str,
    headers: dict[str, str],
    body: dict[str, object] | None = None,
) -> tuple[int, object]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read().decode()
            parsed: object = json.loads(raw) if raw else None
            return response.status, parsed
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            parsed = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            parsed = raw
        return exc.code, parsed


def _record(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        return {}
    return cast(dict[str, object], value)


def _string(record: dict[str, object], key: str) -> str | None:
    value = record.get(key)
    if isinstance(value, str) and value:
        return value
    return None


def create_user(stack: Stack, display_name: str) -> SignedInUser:
    email = f"{display_name.lower().replace(' ', '-')}-{uuid4().hex}@example.com"
    password = f"pw-{uuid4().hex}"
    status, created = _request(
        "POST",
        f"{stack.api_url}/auth/v1/admin/users",
        {
            "Authorization": f"Bearer {stack.service_role_key}",
            "apikey": stack.service_role_key,
            "Content-Type": "application/json",
        },
        {
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"display_name": display_name},
        },
    )
    created_record = _record(created)
    nested = _record(created_record.get("user"))
    user_id = _string(created_record, "id") or _string(nested, "id")
    if status not in {200, 201} or user_id is None:
        raise StackError(f"Could not create {email}: HTTP {status}")

    token_status, token_body = _request(
        "POST",
        f"{stack.api_url}/auth/v1/token?grant_type=password",
        {
            "apikey": stack.anon_key,
            "Content-Type": "application/json",
        },
        {"email": email, "password": password},
    )
    access_token = _string(_record(token_body), "access_token")
    if token_status != 200 or access_token is None:
        delete_user(stack, user_id)
        raise StackError(f"Could not sign in {email}: HTTP {token_status}")

    return SignedInUser(
        id=user_id,
        email=email,
        access_token=access_token,
        display_name=display_name,
    )


def delete_user(stack: Stack, user_id: str) -> None:
    _request(
        "DELETE",
        f"{stack.api_url}/auth/v1/admin/users/{user_id}",
        {
            "Authorization": f"Bearer {stack.service_role_key}",
            "apikey": stack.service_role_key,
        },
    )


def rest_request(
    stack: Stack,
    token: str,
    *,
    method: str = "GET",
    params: str = "select=id,display_name",
    body: dict[str, object] | None = None,
    representation: bool = False,
) -> tuple[int, object]:
    headers = {
        "Authorization": f"Bearer {token}",
        "apikey": stack.anon_key,
        "Accept": "application/json",
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    if representation:
        headers["Prefer"] = "return=representation"
    return _request(
        method,
        f"{stack.api_url}/rest/v1/profiles?{params}",
        headers,
        body,
    )
