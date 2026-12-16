import base64
import io
import json
import zipfile

from tests.unit.base import ApiTestCase


class TestAdminBackup(ApiTestCase):
    def _create_task(self, title: str = "Backup demo") -> str:
        return self.http.post(
            "/api/tasks", json={"title": title, "priority": 2}, expect_status=201
        ).json()["id"]

    def _create_file_artifact(self, task_id: str, payload: bytes) -> int:
        encoded = base64.b64encode(payload).decode("ascii")
        return self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "note.txt",
                "content_base64": encoded,
                "content_type": "text/plain",
            },
            expect_status=201,
        ).json()["id"]

    def test_admin_backup_requires_auth_and_users_admin(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)

        self.http.get("/api/admin/backup/export", expect_status=401)
        self.http.post(
            "/api/admin/backup/import",
            files={"file": ("b.zip", b"PK\x03\x04", "application/zip")},
            data={"confirm": "replace"},
            expect_status=401,
        )

        self.bootstrap_owner()
        self.http.get("/api/admin/backup/export")

        self.logout()
        self.create_member()
        self.login(email="alex@example.com", password=self.member_password)
        self.http.get("/api/admin/backup/export", expect_status=403)
        self.http.post(
            "/api/admin/backup/import",
            files={"file": ("b.zip", b"PK\x03\x04", "application/zip")},
            data={"confirm": "replace"},
            expect_status=403,
        )

    def test_admin_backup_export_zip_contains_sqlite_and_artifact(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task("Alpha pack")
        payload = b"file-bytes-for-backup"
        artifact_id = self._create_file_artifact(task_id, payload)

        res = self.http.get("/api/admin/backup/export")
        assert res.headers["content-type"].startswith("application/zip")
        assert "waymark-instance-backup-" in res.headers.get("content-disposition", "")

        with zipfile.ZipFile(io.BytesIO(res.raw.content)) as zf:
            names = set(zf.namelist())
            assert "manifest.json" in names
            assert "database.sqlite" in names
            assert "artifacts/index.json" in names
            blob_names = [n for n in names if n.startswith("artifacts/blobs/")]
            assert len(blob_names) == 1
            assert zf.read(blob_names[0]) == payload

            manifest = json.loads(zf.read("manifest.json"))
            assert manifest["schema_version"] == 1
            assert manifest["format"] == "waymark.instance_backup.zip"
            assert manifest["exported_at"]
            assert manifest["artifacts_included"] == 1
            assert manifest["artifact_bytes"] == len(payload)
            assert manifest["bundle_sha256"]

            index = json.loads(zf.read("artifacts/index.json"))
            assert len(index) == 1
            assert index[0]["content_included"] is True

        content = self.http.get(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}/content", expect_status=None
        )
        assert content.status == 200
        assert content.raw.content == payload

    def test_admin_backup_round_trip_restores_task_and_artifact(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task("Original title")
        payload = b"round-trip-bytes"
        artifact_id = self._create_file_artifact(task_id, payload)

        backup_zip = self.http.get("/api/admin/backup/export").raw.content

        mutated = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"title": "Mutated after export"},
        ).json()
        assert mutated["title"] == "Mutated after export"

        body = self.http.post(
            "/api/admin/backup/import",
            files={"file": ("backup.zip", backup_zip, "application/zip")},
            data={"confirm": "replace"},
        ).json()
        assert body["artifacts_restored"] == 1
        assert body["artifact_bytes"] == len(payload)
        assert body["exported_at"]

        task = self.http.get(f"/api/tasks/{task_id}").json()
        assert task["task"]["title"] == "Original title"

        content = self.http.get(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}/content", expect_status=None
        )
        assert content.status == 200
        assert content.raw.content == payload

    def test_admin_backup_import_requires_confirm(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        export_bytes = self.http.get("/api/admin/backup/export").raw.content

        self.http.post(
            "/api/admin/backup/import",
            files={"file": ("backup.zip", export_bytes, "application/zip")},
            expect_status=422,
        )

        wrong = self.http.post(
            "/api/admin/backup/import",
            files={"file": ("backup.zip", export_bytes, "application/zip")},
            data={"confirm": "yes"},
            expect_status=400,
        )
        assert "confirm=replace" in wrong.json()["detail"]

    def test_admin_backup_import_rejects_garbage_zip(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        self.http.post(
            "/api/admin/backup/import",
            files={"file": ("backup.zip", b"not-a-zip", "application/zip")},
            data={"confirm": "replace"},
            expect_status=400,
        )

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("readme.txt", "hello")
        self.http.post(
            "/api/admin/backup/import",
            files={"file": ("backup.zip", buf.getvalue(), "application/zip")},
            data={"confirm": "replace"},
            expect_status=400,
        )

        buf2 = io.BytesIO()
        with zipfile.ZipFile(buf2, "w") as zf:
            zf.writestr(
                "manifest.json",
                json.dumps(
                    {
                        "schema_version": 1,
                        "format": "waymark.task_export.zip",
                        "exported_at": "2020-01-01T00:00:00+00:00",
                    }
                ),
            )
            zf.writestr("database.sqlite", b"not-really-sqlite")
        wrong_format = self.http.post(
            "/api/admin/backup/import",
            files={"file": ("backup.zip", buf2.getvalue(), "application/zip")},
            data={"confirm": "replace"},
            expect_status=400,
        )
        assert "Unsupported backup format" in wrong_format.json()["detail"]