from tests.unit.base import ApiTestCase


class TestCollaborators(ApiTestCase):
    def test_collaborators_require_auth(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.get("/api/me/collaborators", expect_status=401)

    def test_collaborators_empty_without_graph(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        assert self.http.get("/api/me/collaborators").json() == []

    def test_invite_alone_does_not_create_collaborator(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.invite_and_register(
            email="invitee@example.com",
            display_name="Invitee Person",
            password=self.member_password,
        )
        assert self.http.get("/api/me/collaborators").json() == []

    def test_invite_with_collaborator_request_pending_until_accept(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.invite_and_register(
            email="alex@example.com",
            display_name="Alex",
            password=self.member_password,
            with_collaborator_request=True,
        )
        assert self.http.get("/api/me/collaborators").json() == []
        outgoing = self.http.get("/api/me/collaborators/requests").json()
        assert len(outgoing) == 1
        assert outgoing[0]["direction"] == "outgoing"
        assert outgoing[0]["email"] == "alex@example.com"

        self.logout()
        self.login(email="alex@example.com", password=self.member_password)
        incoming = self.http.get("/api/me/collaborators/requests").json()
        assert len(incoming) == 1
        req_id = incoming[0]["id"]
        self.http.post(f"/api/me/collaborators/requests/{req_id}/accept")
        assert {r["email"] for r in self.http.get("/api/me/collaborators").json()} == {
            self.default_email
        }

    def test_request_by_email_accept_and_share(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Shared board"}, expect_status=201
        ).json()["id"]
        self.invite_and_register(
            email="alex@example.com",
            display_name="Alex Friend",
            password=self.member_password,
        )
        self.create_member(email="stranger@example.com", display_name="Stranger")

        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=403,
        )

        self.http.post(
            "/api/me/collaborators/requests",
            json={"email": "alex@example.com"},
            expect_status=201,
        )
        self.http.post(
            "/api/me/collaborators/requests",
            json={"email": "nobody@example.com"},
            expect_status=404,
        )

        self.logout()
        self.login(email="alex@example.com", password=self.member_password)
        incoming = self.http.get("/api/me/collaborators/requests").json()
        assert len(incoming) == 1
        self.http.post(f"/api/me/collaborators/requests/{incoming[0]['id']}/accept")

        self.logout()
        self.login(email=self.default_email, password=self.default_password)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        owner_rows = self.http.get("/api/me/collaborators").json()
        assert len(owner_rows) == 1
        assert owner_rows[0]["email"] == "alex@example.com"

        search = self.http.get("/api/me/collaborators", params={"q": "alex@"})
        assert [r["email"] for r in search.json()] == ["alex@example.com"]
        assert self.http.get(
            "/api/me/collaborators", params={"q": "stranger"}
        ).json() == []

        self.logout()
        self.login(email="alex@example.com", password=self.member_password)
        alex_rows = self.http.get("/api/me/collaborators").json()
        assert [r["email"] for r in alex_rows] == [self.default_email]

    def test_remove_collaborator_keeps_task_shares(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Keep share"}, expect_status=201
        ).json()["id"]
        alex = self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.member_password,
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )
        self.http.delete(
            f"/api/me/collaborators/{alex['id']}", expect_status=204
        )
        assert self.http.get("/api/me/collaborators").json() == []
        shares = self.http.get(f"/api/tasks/{task_id}/shares").json()
        assert len(shares) == 1
        assert shares[0]["email"] == "alex@example.com"

        self.logout()
        self.login(email="alex@example.com", password=self.member_password)
        self.http.get(f"/api/tasks/{task_id}")

    def test_collaborators_via_api_token(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.member_password,
        )
        raw, _token_id = self.mint_api_token(user_id=owner["id"])
        self.logout()
        assert [r["email"] for r in self.http.get(
            "/api/me/collaborators", headers=self.bearer(raw)
        ).json()] == ["alex@example.com"]

    def test_member_cannot_mint_invite(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.logout()
        self.create_member(email="alex@example.com", display_name="Alex")
        self.login(email="alex@example.com", password=self.member_password)
        self.http.post("/api/invites", json={}, expect_status=403)

    def test_collaborator_nickname_patch_search_and_uniqueness(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        alex = self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex Friend",
            password=self.member_password,
        )
        blake = self.invite_and_register_contact(
            email="blake@example.com",
            display_name="Blake Friend",
            password=self.member_password,
        )

        assert all(row["nickname"] is None for row in self.http.get(
            "/api/me/collaborators"
        ).json())

        patched = self.http.patch(
            f"/api/me/collaborators/{alex['id']}", json={"nickname": "dana"}
        )
        assert patched.json()["nickname"] == "dana"

        by_nick = self.http.get("/api/me/collaborators", params={"q": "dana"})
        assert [r["id"] for r in by_nick.json()] == [alex["id"]]

        self.http.patch(
            f"/api/me/collaborators/{blake['id']}",
            json={"nickname": "Dana"},
            expect_status=409,
        )

        self.http.patch(
            f"/api/me/collaborators/{blake['id']}", json={"nickname": "blake_ops"}
        )

        cleared = self.http.patch(
            f"/api/me/collaborators/{alex['id']}", json={"nickname": None}
        )
        assert cleared.json()["nickname"] is None

        self.http.patch(
            f"/api/me/collaborators/{blake['id']}",
            json={"nickname": "bad nick!"},
            expect_status=422,
        )

        self.http.patch(
            f"/api/me/collaborators/{blake['id']}", json={"nickname": "בלייק כהן"}
        )

        with_at = self.http.patch(
            f"/api/me/collaborators/{alex['id']}", json={"nickname": "@אלכס"}
        )
        assert with_at.json()["nickname"] == "אלכס"

        self.http.patch(
            "/api/me/collaborators/999999",
            json={"nickname": "ghost"},
            expect_status=404,
        )

    def test_mentionables_scrub_email_without_collaborator_edge(
        self, tmp_path, monkeypatch
    ) -> None:
        """Task co-members can be mentioned; email hidden unless collaborators."""
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Co-mention"}, expect_status=201
        ).json()["id"]
        alex = self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex Friend",
            password=self.member_password,
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
            expect_status=201,
        )
        self.http.delete(
            f"/api/me/collaborators/{alex['id']}", expect_status=204
        )

        alex_row = next(
            r
            for r in self.http.get(f"/api/tasks/{task_id}/mentionables").json()
            if r["user_id"] == alex["id"]
        )
        assert alex_row["display_name"] == "Alex Friend"
        assert alex_row["email"] is None
        assert alex_row["nickname"] is None

        mentioned = self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "hey @Alex Friend"},
            expect_status=201,
        )
        assert alex["id"] in mentioned.json()["mentioned_user_ids"]

        self.link_as_collaborator(
            owner_user_id=owner["id"], contact=self.db_user_by_id(alex["id"])
        )
        alex_again = next(
            r
            for r in self.http.get(f"/api/tasks/{task_id}/mentionables").json()
            if r["user_id"] == alex["id"]
        )
        assert alex_again["email"] == "alex@example.com"

    def test_unicode_nickname_resolves_in_mentions(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Unicode nick"}, expect_status=201
        ).json()["id"]
        alex = self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex Friend",
            password=self.member_password,
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
            expect_status=201,
        )
        self.http.patch(
            f"/api/me/collaborators/{alex['id']}", json={"nickname": "דני"}
        )

        mentioned = self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "שלום @דני"},
            expect_status=201,
        )
        assert alex["id"] in mentioned.json()["mentioned_user_ids"]

    def test_nickname_private_to_viewer(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Mention nick"}, expect_status=201
        ).json()["id"]
        alex = self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex Friend",
            password=self.member_password,
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
            expect_status=201,
        )
        self.http.patch(
            f"/api/me/collaborators/{alex['id']}", json={"nickname": "dana"}
        )

        self.logout()
        self.login(email="alex@example.com", password=self.member_password)
        owner_row = self.http.get("/api/me/collaborators").json()[0]
        assert owner_row["email"] == self.default_email
        assert owner_row["nickname"] is None

        assert self.http.get(
            "/api/me/collaborators", params={"q": "dana"}
        ).json() == []