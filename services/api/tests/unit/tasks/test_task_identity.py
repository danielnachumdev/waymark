"""Per-owner task numbers + short public_id SOT for sharing/API identity."""

from sqlalchemy import select, text

from tests.unit.base import ApiTestCase
from waymark.models import Membership, Role, Task, User
from waymark.models.task_public_id import PUBLIC_ID_LENGTH
from waymark.security import password_hasher


def _assert_short_public_id(value: str) -> None:
    assert len(value) == PUBLIC_ID_LENGTH
    assert value.isalnum()


class TestTaskIdentity(ApiTestCase):
    def _create_owner_user(
        self, email: str, display_name: str, password: str
    ) -> User:
        db = self.open_db()
        try:
            user = User(
                email=email,
                display_name=display_name,
                password_hash=password_hasher.hash(password),
            )
            db.add(user)
            db.flush()
            role = db.scalar(select(Role).where(Role.name == "owner"))
            assert role is not None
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

    def test_two_owners_share_same_local_number_with_distinct_public_ids(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        a1 = self.http.post(
            "/api/tasks", json={"title": "A1"}, expect_status=201
        ).json()
        a2 = self.http.post(
            "/api/tasks", json={"title": "A2"}, expect_status=201
        ).json()
        assert a1["number"] == 1
        assert a2["number"] == 2
        assert a1["id"] != a2["id"]
        _assert_short_public_id(a1["id"])
        _assert_short_public_id(a2["id"])

        self._create_owner_user("alex@example.com", "Alex", "password123")
        self.logout()
        self.login(email="alex@example.com", password="password123")

        body = self.http.post(
            "/api/tasks", json={"title": "B1"}, expect_status=201
        ).json()
        assert body["number"] == 1
        assert body["id"] != a1["id"]
        _assert_short_public_id(body["id"])

        assert self.http.get(f"/api/tasks/{body['id']}").json()["task"]["number"] == 1

    def test_sharing_uses_public_id_not_local_number(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task = self.http.post(
            "/api/tasks", json={"title": "Shared"}, expect_status=201
        ).json()
        public_id = task["id"]
        assert task["number"] == 1

        alex = self._create_owner_user("alex@example.com", "Alex", "password123")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{public_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        detail = self.http.get(f"/api/tasks/{public_id}").json()
        assert detail["task"]["id"] == public_id
        assert detail["task"]["number"] == 1

        own_body = self.http.post(
            "/api/tasks", json={"title": "Alex own"}, expect_status=201
        ).json()
        assert own_body["number"] == 2
        assert own_body["id"] != public_id
        self.http.get(f"/api/tasks/{own_body['id']}")

    def test_sharee_number_does_not_collide_with_owner_number(
        self, tmp_path, monkeypatch
    ) -> None:
        """Owner #N and sharee's personal # for the same task are independent."""
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()

        for title in ("A1", "A2", "A3", "A4"):
            self.http.post("/api/tasks", json={"title": title}, expect_status=201)
        shared = self.http.post(
            "/api/tasks", json={"title": "Shared as owner #5"}, expect_status=201
        ).json()
        assert shared["number"] == 5
        public_id = shared["id"]

        alex = self._create_owner_user("alex@example.com", "Alex", "password123")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.logout()
        self.login(email="alex@example.com", password="password123")
        for title in ("B1", "B2", "B3", "B4"):
            self.http.post("/api/tasks", json={"title": title}, expect_status=201)
        assert (
            self.http.post("/api/tasks", json={"title": "B5"}, expect_status=201).json()[
                "number"
            ]
            == 5
        )

        self.logout()
        self.login(email=self.default_email, password=self.default_password)
        self.http.post(
            f"/api/tasks/{public_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        listed = self.http.get("/api/tasks?roots_only=true").json()
        numbers = sorted(t["number"] for t in listed)
        assert numbers == [1, 2, 3, 4, 5, 6]
        shared_row = next(t for t in listed if t["id"] == public_id)
        assert shared_row["number"] == 6
        assert shared_row["shared"] is True
        assert self.http.get(f"/api/tasks/{public_id}").json()["task"]["number"] == 6

        self.logout()
        self.login(email=self.default_email, password=self.default_password)
        assert self.http.get(f"/api/tasks/{public_id}").json()["task"]["number"] == 5

    def test_unknown_public_id_is_404_not_enumerable(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.get("/api/tasks/000000000000", expect_status=404)

    def test_migration_backfills_public_id_and_owner_numbers(
        self, tmp_path, monkeypatch
    ) -> None:
        """Apply alembic upgrade over legacy rows and assert identity backfill."""
        from alembic import command
        from alembic.config import Config

        from waymark.config import get_settings
        from waymark.db import database

        db_path = tmp_path / "migrate.db"
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
        monkeypatch.setenv("ARTIFACT_STORAGE", "local")
        monkeypatch.setenv("ARTIFACT_LOCAL_ROOT", str(tmp_path / "artifacts"))

        import waymark.models  # noqa: F401

        get_settings.cache_clear()
        database.rebind()

        cfg = Config("alembic.ini")
        command.upgrade(cfg, "c3d4e5f6a7b8")

        with database.engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO users (id, email, display_name, password_hash) "
                    "VALUES (1, 'a@example.com', 'A', 'x'), "
                    "(2, 'b@example.com', 'B', 'y')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO tasks ("
                    "id, owner_user_id, title, body, status, priority, rank, source, "
                    "created_by_user_id, created_at, updated_at"
                    ") VALUES "
                    "(10, 1, 'A-old', NULL, 'backlog', 3, 0.0, 'ui', 1, "
                    "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),"
                    "(11, 1, 'A-new', NULL, 'backlog', 3, 0.0, 'ui', 1, "
                    "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),"
                    "(12, 2, 'B-only', NULL, 'backlog', 3, 0.0, 'ui', 2, "
                    "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                )
            )

        command.upgrade(cfg, "head")
        get_settings.cache_clear()
        database.rebind()

        session = database.session()
        try:
            rows = session.scalars(select(Task).order_by(Task.id)).all()
            assert len(rows) == 3
            by_owner: dict[int, list[Task]] = {}
            for row in rows:
                _assert_short_public_id(row.public_id)
                by_owner.setdefault(row.owner_user_id, []).append(row)
            assert [t.owner_task_number for t in by_owner[1]] == [1, 2]
            assert [t.owner_task_number for t in by_owner[2]] == [1]
            assert len({t.public_id for t in rows}) == 3
        finally:
            session.close()
            get_settings.cache_clear()