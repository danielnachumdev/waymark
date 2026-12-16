import base64

from tests.unit.base import ApiTestCase


class TestAdminStorage(ApiTestCase):
    def _create_task(self, title: str = "Demo task") -> str:
        return self.http.post(
            "/api/tasks", json={"title": title, "priority": 2}, expect_status=201
        ).json()["id"]

    def test_admin_storage_requires_auth_and_users_admin(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.get("/api/admin/storage", expect_status=401)
        self.bootstrap_owner()
        self.http.get("/api/admin/storage")
        self.logout()
        self.create_member()
        self.login(email="alex@example.com", password=self.member_password)
        self.http.get("/api/admin/storage", expect_status=403)

    def test_admin_storage_totals_and_uploader_breakdown(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_a = self._create_task("Alpha docs")
        task_b = self._create_task("Beta dump")

        text = self.http.post(
            f"/api/tasks/{task_a}/artifacts",
            json={"kind": "text", "title": "Note", "content_text": "hello ops"},
            expect_status=201,
        ).json()
        assert text["byte_size"] == 0

        link = self.http.post(
            f"/api/tasks/{task_a}/artifacts",
            json={
                "kind": "link",
                "title": "Spec",
                "content_text": "https://example.com/spec",
            },
            expect_status=201,
        ).json()
        assert link["byte_size"] == 0

        payload_a = base64.b64encode(b"file-bytes-aaa").decode("ascii")
        file_a = self.http.post(
            f"/api/tasks/{task_a}/artifacts",
            json={
                "kind": "file",
                "title": "a.txt",
                "content_base64": payload_a,
                "content_type": "text/plain",
            },
            expect_status=201,
        ).json()
        assert file_a["byte_size"] == len(b"file-bytes-aaa")

        payload_b = base64.b64encode(b"bigger-file-payload!!").decode("ascii")
        file_b = self.http.post(
            f"/api/tasks/{task_b}/artifacts",
            json={
                "kind": "file",
                "title": "b.bin",
                "content_base64": payload_b,
                "content_type": "application/octet-stream",
            },
            expect_status=201,
        ).json()
        assert file_b["byte_size"] == len(b"bigger-file-payload!!")

        body = self.http.get("/api/admin/storage").json()

        assert "blob storage for kind=file" in body["size_note"]
        assert "screenshots on kind=link" in body["size_note"]
        assert body["artifact_count"] == 4
        assert body["stored_bytes"] == len(b"file-bytes-aaa") + len(
            b"bigger-file-payload!!"
        )

        by_kind = {row["kind"]: row for row in body["by_kind"]}
        assert by_kind["file"]["artifact_count"] == 2
        assert by_kind["file"]["stored_bytes"] == body["stored_bytes"]
        assert by_kind["text"]["artifact_count"] == 1
        assert by_kind["text"]["stored_bytes"] == 0
        assert by_kind["link"]["artifact_count"] == 1
        assert by_kind["link"]["stored_bytes"] == 0

        assert len(body["by_uploader"]) == 1
        uploader = body["by_uploader"][0]
        assert uploader["email"] == self.default_email
        assert uploader["display_name"] == self.default_display_name
        assert uploader["artifact_count"] == 4
        assert uploader["stored_bytes"] == body["stored_bytes"]

        assert len(body["top_tasks"]) == 2
        assert body["top_tasks"][0]["task_id"] == task_b
        assert body["top_tasks"][0]["stored_bytes"] == len(b"bigger-file-payload!!")
        assert body["top_tasks"][0]["title"] == "Beta dump"
        assert body["top_tasks"][1]["task_id"] == task_a
        assert body["top_tasks"][1]["stored_bytes"] == len(b"file-bytes-aaa")

    def test_admin_storage_empty_workspace(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        body = self.http.get("/api/admin/storage").json()
        assert body["artifact_count"] == 0
        assert body["stored_bytes"] == 0
        assert body["by_kind"] == []
        assert body["by_uploader"] == []
        assert body["top_tasks"] == []