from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.helpers import bootstrap_owner
from waymark.db import database
from waymark.main import create_app
from waymark.models import Membership, Role, User
from waymark.security import password_hasher

OWNER_PASSWORD = "password1234"
MEMBER_PASSWORD = "SecurePass12"


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text


def _create_member_user(email: str = "alex@example.com") -> User:
    db = database.SessionLocal()
    try:
        role = db.scalar(select(Role).where(Role.name == "member"))
        assert role is not None
        user = User(
            email=email,
            display_name="Alex",
            password_hash=password_hasher.hash(MEMBER_PASSWORD),
        )
        db.add(user)
        db.flush()
        db.add(
            Membership(
                user_id=user.id,
                role_id=role.id,
                scope_type="global",
                scope_task_id=None,
            )
        )
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def test_admin_access_requires_users_admin() -> None:
    client = TestClient(create_app())
    assert client.get("/api/admin/users").status_code == 401
    bootstrap_owner(client)
    assert client.get("/api/admin/users").status_code == 200
    client.post("/api/auth/logout")
    _create_member_user()
    _login(client, "alex@example.com", MEMBER_PASSWORD)
    assert client.get("/api/admin/users").status_code == 403
    assert client.get("/api/admin/roles").status_code == 403
    assert client.get("/api/admin/assignments").status_code == 403


def test_admin_can_manage_users_roles_and_assignments() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)

    created = client.post(
        "/api/admin/users",
        json={
            "email": "dana@example.com",
            "display_name": "Dana",
            "password": MEMBER_PASSWORD,
        },
    )
    assert created.status_code == 201, created.text
    user = created.json()
    assert user["email"] == "dana@example.com"
    assert user["global_roles"][0]["role_name"] == "member"

    patched = client.patch(
        f"/api/admin/users/{user['id']}",
        json={"display_name": "Dana Ops"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["display_name"] == "Dana Ops"

    role = client.post(
        "/api/admin/roles",
        json={
            "name": "reviewer",
            "description": "Read and comment",
            "permission_codes": ["tasks:read", "tasks:comment"],
        },
    )
    assert role.status_code == 201, role.text
    role_id = role.json()["id"]
    assert role.json()["is_system"] is False
    assert set(role.json()["permission_codes"]) == {"tasks:read", "tasks:comment"}

    updated = client.patch(
        f"/api/admin/roles/{role_id}",
        json={"permission_codes": ["tasks:read"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["permission_codes"] == ["tasks:read"]

    assigned = client.post(
        "/api/admin/assignments",
        json={"user_id": user["id"], "role_id": role_id},
    )
    assert assigned.status_code == 201, assigned.text
    membership_id = assigned.json()["id"]

    roles = {row["name"]: row for row in client.get("/api/admin/roles").json()}
    assert roles["reviewer"]["global_assignment_count"] == 1
    owner_role_id = roles["owner"]["id"]

    blocked_system = client.patch(
        f"/api/admin/roles/{owner_role_id}",
        json={"description": "nope"},
    )
    assert blocked_system.status_code == 409

    still_assigned = client.delete(f"/api/admin/roles/{role_id}")
    assert still_assigned.status_code == 409

    revoked = client.delete(f"/api/admin/assignments/{membership_id}")
    assert revoked.status_code == 204, revoked.text

    deleted = client.delete(f"/api/admin/roles/{role_id}")
    assert deleted.status_code == 204, deleted.text


def test_cannot_remove_last_admin_or_system_role() -> None:
    client = TestClient(create_app())
    owner = bootstrap_owner(client)
    assignments = client.get("/api/admin/assignments").json()
    owner_rows = [
        row
        for row in assignments
        if row["user_id"] == owner["id"] and row["role_name"] == "owner"
    ]
    assert owner_rows
    blocked = client.delete(f"/api/admin/assignments/{owner_rows[0]['id']}")
    assert blocked.status_code == 409

    roles = client.get("/api/admin/roles").json()
    owner_role = next(row for row in roles if row["name"] == "owner")
    assert client.delete(f"/api/admin/roles/{owner_role['id']}").status_code == 409
