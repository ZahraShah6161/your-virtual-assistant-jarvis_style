from tests.stack import (
    SignedInUser,
    Stack,
    create_user,
    delete_user,
    load_stack,
    rest_request,
)


def _rows(body: object) -> list[dict[str, object]]:
    if not isinstance(body, list):
        return []
    rows: list[dict[str, object]] = []
    for item in body:
        if isinstance(item, dict):
            rows.append(item)
    return rows


def _ids(rows: list[dict[str, object]]) -> set[str]:
    found: set[str] = set()
    for row in rows:
        value = row.get("id")
        if isinstance(value, str):
            found.add(value)
    return found


def _visible_ids(stack: Stack, token: str) -> set[str]:
    status, body = rest_request(stack, token)
    assert status == 200
    return _ids(_rows(body))


def test_user_cannot_read_another_users_profile() -> None:
    stack = load_stack()
    user_a = create_user(stack, "User A")
    user_b: SignedInUser | None = None
    try:
        user_b = create_user(stack, "User B")

        visible_to_a = _visible_ids(stack, user_a.access_token)
        visible_to_b = _visible_ids(stack, user_b.access_token)
        visible_to_service = _visible_ids(stack, stack.service_role_key)

        assert visible_to_a == {user_a.id}
        assert visible_to_b == {user_b.id}
        assert {user_a.id, user_b.id} <= visible_to_service

        status, filtered = rest_request(
            stack,
            user_a.access_token,
            params=f"select=id,display_name&id=eq.{user_b.id}",
        )
        assert status == 200
        assert filtered == []

        status, own = rest_request(
            stack,
            user_a.access_token,
            params=f"select=id,display_name&id=eq.{user_a.id}",
        )
        assert status == 200
        assert own == [{"id": user_a.id, "display_name": "User A"}]

        status, patched = rest_request(
            stack,
            user_a.access_token,
            method="PATCH",
            params=f"id=eq.{user_b.id}",
            body={"display_name": "taken"},
            representation=True,
        )
        assert status in {200, 204}
        assert patched in ([], None)

        assert _visible_ids(stack, user_b.access_token) == {user_b.id}
        status, reread = rest_request(
            stack,
            user_b.access_token,
            params=f"select=display_name&id=eq.{user_b.id}",
        )
        assert status == 200
        assert reread == [{"display_name": "User B"}]
    finally:
        delete_user(stack, user_a.id)
        if user_b is not None:
            delete_user(stack, user_b.id)
