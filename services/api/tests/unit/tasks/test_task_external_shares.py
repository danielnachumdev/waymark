import base64
from datetime import UTC, datetime, timedelta

from tests.unit.base import ApiTestCase


class TestTaskExternalShares(ApiTestCase):
    def _create_task(self, title: str = "Shared externally") -> str:
        return self.http.post(
            "/api/tasks", json={"title": title, "priority": 2}, expect_status=201
        ).json()["id"]

    def test_create_list_and_guest_detail(self, tmp_path, monkeypatch) -> None:
        self.boot_client(
            tmp_path,
            monkeypatch,
            extra_env={"ARTIFACT_LOCAL_ROOT": str(tmp_path / "arts")},
        )
        self.bootstrap_owner()
        task_id = self._create_task()
        child_id = self.http.post(
            "/api/tasks", json={"title": "Child", "parent_task_id": task_id}, expect_status=201
        ).json()["id"]
        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "note.txt",
                "content_base64": base64.b64encode(b"guest-bytes").decode("ascii"),
                "content_type": "text/plain",
            },
            expect_status=201,
        ).json()["id"]
        self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "Hello guest"},
            expect_status=201,
        )
        first = self.http.post(
            f"/api/tasks/{task_id}/external-shares",
            json={"name": "Public readout"},
            expect_status=201,
        )
        token = first.json()["token"]
        assert token.startswith("wxs_")
        self.http.post(
            f"/api/tasks/{task_id}/external-shares",
            json={"name": "Partner link"},
            expect_status=201,
        )
        listed = self.http.get(f"/api/tasks/{task_id}/external-shares").json()
        assert len(listed) == 2
        assert all("token" not in row for row in listed)
        guest_http = self.http_for(self.fresh_client())
        payload = guest_http.get(f"/api/public/shares/{token}").json()
        assert payload["task"]["id"] == task_id
        assert payload["task"]["unread"] is False
        assert payload["task"]["shared"] is False
        assert payload["task"]["claimed_by_token_id"] is None
        assert "watching" not in payload
        assert payload["artifacts"][0]["can_modify"] is False
        assert [c["id"] for c in payload["children"]] == [child_id]
        assert any(c["body"] == "Hello guest" for c in payload["comments"])
        content = guest_http.get(
            f"/api/public/shares/{token}/artifacts/{artifact_id}/content"
        )
        assert content.raw.content == b"guest-bytes"
        activity = guest_http.get(f"/api/public/shares/{token}/activity").json()
        kinds = {item["kind"] for item in activity["items"]}
        assert "comment" in kinds
        hack = guest_http.patch(
            f"/api/tasks/{task_id}", json={"title": "Hacked"}, expect_status=None
        )
        assert hack.status in {401, 403, 404}

    def test_revoke_expiry_and_wrong_token(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()
        created = self.http.post(
            f"/api/tasks/{task_id}/external-shares",
            json={"name": "Temp"},
            expect_status=201,
        )
        share_id, token = created.json()["id"], created.json()["token"]
        guest_http = self.http_for(self.fresh_client())
        guest_http.get(f"/api/public/shares/{token}")
        self.http.post(
            f"/api/tasks/{task_id}/external-shares/{share_id}/revoke"
        )
        guest_http.get(f"/api/public/shares/{token}", expect_status=404)
        expired = self.http.post(
            f"/api/tasks/{task_id}/external-shares",
            json={
                "name": "Expired",
                "expires_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            },
            expect_status=201,
        )
        guest_http.get(
            f"/api/public/shares/{expired.json()['token']}", expect_status=404
        )
        guest_http.get("/api/public/shares/wxs_not-a-real-token", expect_status=404)

    def test_rotate_invalidates_old_token(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()
        created = self.http.post(
            f"/api/tasks/{task_id}/external-shares",
            json={"name": "Rotate me"},
            expect_status=201,
        )
        share_id, old = created.json()["id"], created.json()["token"]
        new = self.http.post(
            f"/api/tasks/{task_id}/external-shares/{share_id}/rotate"
        ).json()["token"]
        guest_http = self.http_for(self.fresh_client())
        guest_http.get(f"/api/public/shares/{old}", expect_status=404)
        guest_http.get(f"/api/public/shares/{new}")

    def test_patch_rename_and_expiry(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()
        share_id = self.http.post(
            f"/api/tasks/{task_id}/external-shares",
            json={"name": "Old name"},
            expect_status=201,
        ).json()["id"]
        expires = (datetime.now(UTC) + timedelta(days=3)).isoformat()
        patched = self.http.patch(
            f"/api/tasks/{task_id}/external-shares/{share_id}",
            json={"name": "New name", "expires_at": expires},
        )
        assert patched.json()["name"] == "New name"
        cleared = self.http.patch(
            f"/api/tasks/{task_id}/external-shares/{share_id}",
            json={"clear_expires_at": True},
        )
        assert cleared.json()["expires_at"] is None

    def test_token_cannot_read_other_task_artifact(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(
            tmp_path,
            monkeypatch,
            extra_env={"ARTIFACT_LOCAL_ROOT": str(tmp_path / "arts")},
        )
        self.bootstrap_owner()
        task_a = self._create_task("Task A")
        task_b = self._create_task("Task B")
        art_b = self.http.post(
            f"/api/tasks/{task_b}/artifacts",
            json={
                "kind": "file",
                "title": "secret.txt",
                "content_base64": base64.b64encode(b"secret").decode("ascii"),
                "content_type": "text/plain",
            },
            expect_status=201,
        ).json()["id"]
        token = self.http.post(
            f"/api/tasks/{task_a}/external-shares",
            json={"name": "A only"},
            expect_status=201,
        ).json()["token"]
        self.http_for(self.fresh_client()).get(
            f"/api/public/shares/{token}/artifacts/{art_b}/content",
            expect_status=404,
        )

    def test_non_writer_cannot_mint_links(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()
        self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.default_password,
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )
        self.logout()
        self.login(email="alex@example.com", password=self.default_password)
        deny = self.http.post(
            f"/api/tasks/{task_id}/external-shares",
            json={"name": "Nope"},
            expect_status=None,
        )
        assert deny.status in {403, 404}
        list_denied = self.http.get(
            f"/api/tasks/{task_id}/external-shares", expect_status=None
        )
        assert list_denied.status in {403, 404}