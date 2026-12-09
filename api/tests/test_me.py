from fastapi.testclient import TestClient

from app.main import app
from tests.stack import create_user, delete_user, load_stack


def test_me_rejects_missing_token() -> None:
    with TestClient(app) as client:
        response = client.get("/me")

    assert response.status_code == 401


def test_me_rejects_invalid_token() -> None:
    with TestClient(app) as client:
        response = client.get("/me", headers={"Authorization": "Bearer not-a-jwt"})

    assert response.status_code == 401


def test_me_rejects_anon_key() -> None:
    stack = load_stack()
    stack.apply_api_env()

    with TestClient(app) as client:
        response = client.get(
            "/me",
            headers={"Authorization": f"Bearer {stack.anon_key}"},
        )

    assert response.status_code == 401


def test_me_accepts_supabase_access_token() -> None:
    stack = load_stack()
    stack.apply_api_env()
    user = create_user(stack, "Me")
    try:
        with TestClient(app) as client:
            response = client.get(
                "/me",
                headers={"Authorization": f"Bearer {user.access_token}"},
            )
    finally:
        delete_user(stack, user.id)

    assert response.status_code == 200
    assert response.json() == {"id": user.id, "email": user.email}
