from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.helpers import (
    bearer,
    bootstrap_owner,
    db_user_by_id,
    invite_and_register,
    invite_and_register_contact,
    link_as_collaborator,
    mint_api_token,
)
from waymark.db import database
from waymark.main import create_app
from waymark.models import Membership, Role, User
from waymark.security import password_hasher

MEMBER_PASSWORD = "SecurePass12"


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text


def _create_member(
    email: str, display_name: str, *, password: str = MEMBER_PASSWORD
) -> User:
    db = database.SessionLocal()
    try:
        role = db.scalar(select(Role).where(Role.name == "member"))
        assert role is not None
        user = User(
            email=email,
            display_name=display_name,
            password_hash=password_hasher.hash(password),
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
        db.expunge(user)
        return user
    finally:
        db.close()


def test_collaborators_require_auth() -> None:
    client = TestClient(create_app())
    assert client.get("/api/me/collaborators").status_code == 401


def test_collaborators_empty_without_graph() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    res = client.get("/api/me/collaborators")
    assert res.status_code == 200
    assert res.json() == []


def test_invite_alone_does_not_create_collaborator() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    invite_and_register(
        client,
        email="invitee@example.com",
        display_name="Invitee Person",
        password=MEMBER_PASSWORD,
    )
    contacts = client.get("/api/me/collaborators")
    assert contacts.status_code == 200
    assert contacts.json() == []


def test_invite_with_collaborator_request_pending_until_accept() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    invite_and_register(
        client,
        email="alex@example.com",
        display_name="Alex",
        password=MEMBER_PASSWORD,
        with_collaborator_request=True,
    )
    owner_list = client.get("/api/me/collaborators")
    assert owner_list.json() == []
    outgoing = client.get("/api/me/collaborators/requests")
    assert outgoing.status_code == 200
    assert len(outgoing.json()) == 1
    assert outgoing.json()[0]["direction"] == "outgoing"
    assert outgoing.json()[0]["email"] == "alex@example.com"

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", MEMBER_PASSWORD)
    incoming = client.get("/api/me/collaborators/requests")
    assert len(incoming.json()) == 1
    req_id = incoming.json()[0]["id"]
    accepted = client.post(f"/api/me/collaborators/requests/{req_id}/accept")
    assert accepted.status_code == 200, accepted.text
    assert {r["email"] for r in client.get("/api/me/collaborators").json()} == {
        "ops@example.com"
    }


def test_request_by_email_accept_and_share() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    task_id = client.post("/api/tasks", json={"title": "Shared board"}).json()["id"]
    alex = invite_and_register(
        client,
        email="alex@example.com",
        display_name="Alex Friend",
        password=MEMBER_PASSWORD,
    )
    _ = alex
    stranger = _create_member("stranger@example.com", "Stranger")
    _ = stranger

    forbidden = client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "alex@example.com", "role": "viewer"},
    )
    assert forbidden.status_code == 403

    created = client.post(
        "/api/me/collaborators/requests",
        json={"email": "alex@example.com"},
    )
    assert created.status_code == 201, created.text
    missing = client.post(
        "/api/me/collaborators/requests",
        json={"email": "nobody@example.com"},
    )
    assert missing.status_code == 404

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", MEMBER_PASSWORD)
    incoming = client.get("/api/me/collaborators/requests").json()
    assert len(incoming) == 1
    assert (
        client.post(
            f"/api/me/collaborators/requests/{incoming[0]['id']}/accept"
        ).status_code
        == 200
    )

    client.post("/api/auth/logout")
    _login(client, "ops@example.com", "password1234")
    share = client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "alex@example.com", "role": "viewer"},
    )
    assert share.status_code == 201, share.text

    owner_rows = client.get("/api/me/collaborators").json()
    assert len(owner_rows) == 1
    assert owner_rows[0]["email"] == "alex@example.com"

    search = client.get("/api/me/collaborators", params={"q": "alex@"})
    assert [r["email"] for r in search.json()] == ["alex@example.com"]
    miss = client.get("/api/me/collaborators", params={"q": "stranger"})
    assert miss.json() == []

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", MEMBER_PASSWORD)
    alex_rows = client.get("/api/me/collaborators").json()
    assert [r["email"] for r in alex_rows] == ["ops@example.com"]


def test_remove_collaborator_keeps_task_shares() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    task_id = client.post("/api/tasks", json={"title": "Keep share"}).json()["id"]
    alex = invite_and_register_contact(
        client,
        email="alex@example.com",
        display_name="Alex",
        password=MEMBER_PASSWORD,
    )
    assert (
        client.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
        ).status_code
        == 201
    )
    removed = client.delete(f"/api/me/collaborators/{alex['id']}")
    assert removed.status_code == 204
    assert client.get("/api/me/collaborators").json() == []
    shares = client.get(f"/api/tasks/{task_id}/shares")
    assert shares.status_code == 200
    assert len(shares.json()) == 1
    assert shares.json()[0]["email"] == "alex@example.com"

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", MEMBER_PASSWORD)
    detail = client.get(f"/api/tasks/{task_id}")
    assert detail.status_code == 200


def test_collaborators_via_api_token() -> None:
    client = TestClient(create_app())
    owner = bootstrap_owner(client)
    invite_and_register_contact(
        client,
        email="alex@example.com",
        display_name="Alex",
        password=MEMBER_PASSWORD,
    )
    raw, _token_id = mint_api_token(user_id=owner["id"])
    client.post("/api/auth/logout")
    res = client.get("/api/me/collaborators", headers=bearer(raw))
    assert res.status_code == 200
    assert [r["email"] for r in res.json()] == ["alex@example.com"]


def test_member_cannot_mint_invite() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    client.post("/api/auth/logout")
    _create_member("alex@example.com", "Alex")
    _login(client, "alex@example.com", MEMBER_PASSWORD)
    forbidden = client.post("/api/invites", json={})
    assert forbidden.status_code == 403


def test_collaborator_nickname_patch_search_and_uniqueness() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    alex = invite_and_register_contact(
        client,
        email="alex@example.com",
        display_name="Alex Friend",
        password=MEMBER_PASSWORD,
    )
    blake = invite_and_register_contact(
        client,
        email="blake@example.com",
        display_name="Blake Friend",
        password=MEMBER_PASSWORD,
    )

    listed = client.get("/api/me/collaborators")
    assert listed.status_code == 200
    assert all(row["nickname"] is None for row in listed.json())

    patched = client.patch(
        f"/api/me/collaborators/{alex['id']}", json={"nickname": "dana"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["nickname"] == "dana"

    by_nick = client.get("/api/me/collaborators", params={"q": "dana"})
    assert [r["id"] for r in by_nick.json()] == [alex["id"]]

    conflict = client.patch(
        f"/api/me/collaborators/{blake['id']}", json={"nickname": "Dana"}
    )
    assert conflict.status_code == 409, conflict.text

    blake_nick = client.patch(
        f"/api/me/collaborators/{blake['id']}", json={"nickname": "blake_ops"}
    )
    assert blake_nick.status_code == 200

    cleared = client.patch(
        f"/api/me/collaborators/{alex['id']}", json={"nickname": None}
    )
    assert cleared.status_code == 200
    assert cleared.json()["nickname"] is None

    bad = client.patch(
        f"/api/me/collaborators/{blake['id']}", json={"nickname": "bad nick!"}
    )
    assert bad.status_code == 422

    hebrew = client.patch(
        f"/api/me/collaborators/{blake['id']}", json={"nickname": "בלייק כהן"}
    )
    assert hebrew.status_code == 200, hebrew.text

    with_at = client.patch(
        f"/api/me/collaborators/{alex['id']}", json={"nickname": "@אלכס"}
    )
    assert with_at.status_code == 200, with_at.text
    assert with_at.json()["nickname"] == "אלכס"

    missing = client.patch("/api/me/collaborators/999999", json={"nickname": "ghost"})
    assert missing.status_code == 404


def test_mentionables_scrub_email_without_collaborator_edge() -> None:
    """Task co-members can be mentioned; email hidden unless collaborators."""
    client = TestClient(create_app())
    owner = bootstrap_owner(client)
    task_id = client.post("/api/tasks", json={"title": "Co-mention"}).json()["id"]
    alex = invite_and_register_contact(
        client,
        email="alex@example.com",
        display_name="Alex Friend",
        password=MEMBER_PASSWORD,
    )
    assert (
        client.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
        ).status_code
        == 201
    )
    # Remove collaborator edge but keep share.
    assert client.delete(f"/api/me/collaborators/{alex['id']}").status_code == 204

    mentionables = client.get(f"/api/tasks/{task_id}/mentionables")
    assert mentionables.status_code == 200
    alex_row = next(r for r in mentionables.json() if r["user_id"] == alex["id"])
    assert alex_row["display_name"] == "Alex Friend"
    assert alex_row["email"] is None
    assert alex_row["nickname"] is None

    mentioned = client.post(
        f"/api/tasks/{task_id}/comments",
        json={"body": "hey @Alex Friend"},
    )
    assert mentioned.status_code == 201, mentioned.text
    assert alex["id"] in mentioned.json()["mentioned_user_ids"]

    link_as_collaborator(
        owner_user_id=owner["id"], contact=db_user_by_id(alex["id"])
    )
    again = client.get(f"/api/tasks/{task_id}/mentionables").json()
    alex_again = next(r for r in again if r["user_id"] == alex["id"])
    assert alex_again["email"] == "alex@example.com"


def test_unicode_nickname_resolves_in_mentions() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    task_id = client.post("/api/tasks", json={"title": "Unicode nick"}).json()["id"]
    alex = invite_and_register_contact(
        client,
        email="alex@example.com",
        display_name="Alex Friend",
        password=MEMBER_PASSWORD,
    )
    assert (
        client.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
        ).status_code
        == 201
    )
    assert (
        client.patch(
            f"/api/me/collaborators/{alex['id']}", json={"nickname": "דני"}
        ).status_code
        == 200
    )

    mentioned = client.post(
        f"/api/tasks/{task_id}/comments",
        json={"body": "שלום @דני"},
    )
    assert mentioned.status_code == 201, mentioned.text
    assert alex["id"] in mentioned.json()["mentioned_user_ids"]


def test_nickname_private_to_viewer() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    task_id = client.post("/api/tasks", json={"title": "Mention nick"}).json()["id"]
    alex = invite_and_register_contact(
        client,
        email="alex@example.com",
        display_name="Alex Friend",
        password=MEMBER_PASSWORD,
    )
    assert (
        client.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
        ).status_code
        == 201
    )
    assert (
        client.patch(
            f"/api/me/collaborators/{alex['id']}", json={"nickname": "dana"}
        ).status_code
        == 200
    )

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", MEMBER_PASSWORD)
    alex_collabs = client.get("/api/me/collaborators")
    assert alex_collabs.status_code == 200
    owner_row = alex_collabs.json()[0]
    assert owner_row["email"] == "ops@example.com"
    assert owner_row["nickname"] is None

    leak = client.get("/api/me/collaborators", params={"q": "dana"})
    assert leak.json() == []
