import base64
import io
import json
import zipfile

from tests.unit.base import ApiTestCase
from waymark.models import User
from waymark.security import password_hasher


class TestTaskExport(ApiTestCase):
    def _bare_user(
        self, *, email: str, display_name: str, password: str
    ) -> User:
        db = self.open_db()
        try:
            user = User(
                email=email,
                display_name=display_name,
                password_hash=password_hasher.hash(password),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            db.expunge(user)
            return user
        finally:
            db.close()
    def _create_task(self, title: str = "Audit case") -> int:
        return self.http.post(
            "/api/tasks",
            json={"title": title, "priority": 2, "description": "case notes"},
            expect_status=201,
        ).json()["id"]

    def _open_export(self, task_id: int) -> zipfile.ZipFile:
        res = self.http.get(f"/api/tasks/{task_id}/export").raw
        assert res.headers["content-type"].startswith("application/zip")
        assert "waymark-task-" in res.headers.get("content-disposition", "")
        return zipfile.ZipFile(io.BytesIO(res.content))

    def test_export_includes_task_events_artifacts(
        self, tmp_path, monkeypatch
    ) -> None:
        artifact_root = tmp_path / "arts"
        self.boot_client(
            tmp_path,
            monkeypatch,
            extra_env={"ARTIFACT_LOCAL_ROOT": str(artifact_root)},
        )
        self.bootstrap_owner()
        task_id = self._create_task()

        text_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Note", "content_text": "hello audit"},
            expect_status=201,
        ).json()["id"]

        payload = base64.b64encode(b"file-bytes").decode("ascii")
        file_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "demo-note.txt",
                "content_base64": payload,
                "content_type": "text/plain",
            },
            expect_status=201,
        ).json()["id"]

        self.http.post(
            "/api/tasks",
            json={"title": "Child step", "parent_task_id": task_id},
            expect_status=201,
        )

        with self._open_export(task_id) as zf:
            names = set(zf.namelist())
            assert {
                "manifest.json",
                "task.json",
                "events.json",
                "links.json",
                "children.json",
                "artifacts/index.json",
            } <= names

            manifest = json.loads(zf.read("manifest.json"))
            assert manifest["schema_version"] == 1
            assert manifest["format"] == "waymark.task_export.zip"
            assert manifest["task_id"] == task_id
            assert manifest["bundle_sha256"]

            task = json.loads(zf.read("task.json"))
            assert task["id"] == task_id
            assert task["title"] == "Audit case"
            assert task["description"] == "case notes"

            events = json.loads(zf.read("events.json"))
            assert isinstance(events, list)
            assert any(e["type"] == "created" for e in events)
            assert any(e["type"] == "artifact_added" for e in events)
            assert events[0]["type"] == "created"

            children = json.loads(zf.read("children.json"))
            assert len(children) == 1
            assert children[0]["title"] == "Child step"

            index = json.loads(zf.read("artifacts/index.json"))
            by_id = {row["id"]: row for row in index}
            assert by_id[text_id]["content_included"] is True
            assert by_id[file_id]["content_included"] is True
            assert zf.read(by_id[text_id]["content_path"]) == b"hello audit"
            assert zf.read(by_id[file_id]["content_path"]) == b"file-bytes"

    def test_export_allows_shared_viewer_not_stranger(
        self, tmp_path, monkeypatch
    ) -> None:
        """RBAC: anyone with tasks:read on the task may export (not owner-only)."""
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self._create_task()
        alex = self._bare_user(
            email="alex@example.com",
            display_name="Alex",
            password="password123",
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        self.http.get(f"/api/tasks/{task_id}/export", expect_status=403)

        self.logout()
        self.login(email=self.default_email, password=self.default_password)
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        allowed = self.http.get(f"/api/tasks/{task_id}/export").raw
        assert allowed.headers["content-type"].startswith("application/zip")

    def test_export_missing_blob_still_includes_metadata(
        self, tmp_path, monkeypatch
    ) -> None:
        artifact_root = tmp_path / "arts"
        self.boot_client(
            tmp_path,
            monkeypatch,
            extra_env={"ARTIFACT_LOCAL_ROOT": str(artifact_root)},
        )
        self.bootstrap_owner()
        task_id = self._create_task()

        payload = base64.b64encode(b"gone-soon").decode("ascii")
        body = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "ephemeral.bin",
                "content_base64": payload,
                "content_type": "application/octet-stream",
            },
            expect_status=201,
        ).json()
        stored = artifact_root / body["storage_key"]
        assert stored.is_file()
        stored.unlink()

        with self._open_export(task_id) as zf:
            index = json.loads(zf.read("artifacts/index.json"))
            assert len(index) == 1
            assert index[0]["content_included"] is False
            assert index[0]["content_error"] == "storage_missing"
            assert index[0]["content_path"] not in zf.namelist()