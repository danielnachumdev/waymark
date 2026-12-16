from tests.unit.base import ApiTestCase


class TestAdminAccess(ApiTestCase):
    def test_admin_access_requires_users_admin(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.get("/api/admin/users", expect_status=401)
        self.bootstrap_owner()
        self.http.get("/api/admin/users")
        self.logout()
        self.create_member()
        self.login(email="alex@example.com", password=self.member_password)
        self.http.get("/api/admin/users", expect_status=403)
        self.http.get("/api/admin/roles", expect_status=403)
        self.http.get("/api/admin/assignments", expect_status=403)

    def test_admin_can_manage_users_roles_and_assignments(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        user = self.http.post(
            "/api/admin/users",
            json={
                "email": "dana@example.com",
                "display_name": "Dana",
                "password": self.member_password,
            },
            expect_status=201,
        ).json()
        assert user["email"] == "dana@example.com"
        assert user["global_roles"][0]["role_name"] == "member"

        patched = self.http.patch(
            f"/api/admin/users/{user['id']}",
            json={"display_name": "Dana Ops"},
        ).json()
        assert patched["display_name"] == "Dana Ops"

        role = self.http.post(
            "/api/admin/roles",
            json={
                "name": "reviewer",
                "description": "Read and comment",
                "permission_codes": ["tasks:read", "tasks:comment"],
            },
            expect_status=201,
        ).json()
        role_id = role["id"]
        assert role["is_system"] is False
        assert set(role["permission_codes"]) == {"tasks:read", "tasks:comment"}

        updated = self.http.patch(
            f"/api/admin/roles/{role_id}",
            json={"permission_codes": ["tasks:read"]},
        ).json()
        assert updated["permission_codes"] == ["tasks:read"]

        membership_id = self.http.post(
            "/api/admin/assignments",
            json={"user_id": user["id"], "role_id": role_id},
            expect_status=201,
        ).json()["id"]

        roles = {row["name"]: row for row in self.http.get("/api/admin/roles").json()}
        assert roles["reviewer"]["global_assignment_count"] == 1
        owner_role_id = roles["owner"]["id"]

        self.http.patch(
            f"/api/admin/roles/{owner_role_id}",
            json={"description": "nope"},
            expect_status=409,
        )
        self.http.delete(f"/api/admin/roles/{role_id}", expect_status=409)

        self.http.delete(f"/api/admin/assignments/{membership_id}", expect_status=204)
        self.http.delete(f"/api/admin/roles/{role_id}", expect_status=204)

    def test_cannot_remove_last_admin_or_system_role(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        assignments = self.http.get("/api/admin/assignments").json()
        owner_rows = [
            row
            for row in assignments
            if row["user_id"] == owner["id"] and row["role_name"] == "owner"
        ]
        assert owner_rows
        self.http.delete(
            f"/api/admin/assignments/{owner_rows[0]['id']}", expect_status=409
        )

        roles = self.http.get("/api/admin/roles").json()
        owner_role = next(row for row in roles if row["name"] == "owner")
        self.http.delete(f"/api/admin/roles/{owner_role['id']}", expect_status=409)