import base64
from pathlib import Path

from tests.unit.base import ApiTestCase
from waymark.models import Artifact


class TestArtifactsApi(ApiTestCase):
    def _create_task(self) -> str:
        return self.http.post(
            "/api/tasks", json={"title": "Demo task", "priority": 2}, expect_status=201
        ).json()["id"]

    def _user_without_membership(self, email: str, display_name: str, password: str):
        from waymark.models import User
        from waymark.security import password_hasher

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

    def test_artifact_crud_text_and_file(self, tmp_path: Path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        artifact_root = tmp_path / "artifacts"
        task_id = self._create_task()

        created = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Note", "content_text": "hello ops"},
            expect_status=201,
        ).json()
        text_id = created["id"]
        assert created["storage_key"] is None
        assert created["byte_size"] == 0

        listed = self.http.get(f"/api/tasks/{task_id}/artifacts").json()
        assert len(listed) == 1
        assert listed[0]["byte_size"] == 0

        assert (
            self.http.get(f"/api/tasks/{task_id}/artifacts/{text_id}").json()["title"]
            == "Note"
        )

        assert (
            self.http.get(f"/api/tasks/{task_id}/artifacts/{text_id}/content").raw.content
            == b"hello ops"
        )

        patched = self.http.patch(
            f"/api/tasks/{task_id}/artifacts/{text_id}",
            json={"title": "Updated note", "content_text": "revised"},
        ).json()
        assert patched["title"] == "Updated note"
        assert patched["byte_size"] == 0

        payload = base64.b64encode(b"file-bytes").decode("ascii")
        file_body = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "demo.txt",
                "content_base64": payload,
                "content_type": "text/plain",
            },
            expect_status=201,
        ).json()
        assert file_body["storage_key"]
        assert file_body["content_type"] == "text/plain"
        assert file_body["byte_size"] == len(b"file-bytes")
        file_id = file_body["id"]

        by_id = {row["id"]: row for row in self.http.get("/api/artifacts").json()["items"]}
        assert by_id[text_id]["byte_size"] == 0
        assert by_id[file_id]["byte_size"] == len(b"file-bytes")

        stored = artifact_root / file_body["storage_key"]
        assert stored.is_file()
        assert stored.read_bytes() == b"file-bytes"

        downloaded = self.http.get(f"/api/tasks/{task_id}/artifacts/{file_id}/content")
        assert downloaded.raw.content == b"file-bytes"
        assert downloaded.headers["content-type"].startswith("text/plain")

        replaced = base64.b64encode(b"new-bytes").decode("ascii")
        assert (
            self.http.patch(
                f"/api/tasks/{task_id}/artifacts/{file_id}",
                json={"content_base64": replaced, "content_type": "text/plain"},
            ).json()["byte_size"]
            == len(b"new-bytes")
        )
        assert (
            self.http.get(f"/api/tasks/{task_id}/artifacts/{file_id}/content").raw.content
            == b"new-bytes"
        )

        self.http.delete(f"/api/tasks/{task_id}/artifacts/{file_id}", expect_status=204)
        assert not stored.exists()
        self.http.get(f"/api/tasks/{task_id}/artifacts/{file_id}", expect_status=404)

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        events = {e["type"] for e in detail["events"]}
        assert "artifact_added" in events
        assert "artifact_updated" in events
        assert "artifact_deleted" in events
        assert len(detail["artifacts"]) == 1

    def test_artifact_file_requires_base64(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()

        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "file", "title": "empty.bin"},
            expect_status=400,
        )
        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "bad.bin",
                "content_base64": "!!!not-base64!!!",
            },
            expect_status=400,
        )

    def test_artifact_file_rejects_over_max_bytes(self, tmp_path, monkeypatch) -> None:
        self.boot_client(
            tmp_path, monkeypatch, extra_env={"ARTIFACT_MAX_BYTES": "8"}
        )
        self.bootstrap_owner()
        task_id = self._create_task()

        over = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "too-big.bin",
                "content_base64": base64.b64encode(b"012345678").decode("ascii"),
                "content_type": "application/octet-stream",
            },
            expect_status=413,
        ).json()
        assert "8 bytes" in over["detail"]

        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "tiny.bin",
                "content_base64": base64.b64encode(b"ok").decode("ascii"),
                "content_type": "application/octet-stream",
            },
            expect_status=201,
        ).json()["id"]

        self.http.patch(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}",
            json={"content_base64": base64.b64encode(b"012345678").decode("ascii")},
            expect_status=413,
        )

    def test_artifact_file_allows_under_max_bytes(self, tmp_path, monkeypatch) -> None:
        self.boot_client(
            tmp_path, monkeypatch, extra_env={"ARTIFACT_MAX_BYTES": "16"}
        )
        self.bootstrap_owner()
        task_id = self._create_task()
        payload = b"0123456789abcdef"
        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "exact.bin",
                "content_base64": base64.b64encode(payload).decode("ascii"),
                "content_type": "application/octet-stream",
            },
            expect_status=201,
        ).json()["id"]
        assert (
            self.http.get(
                f"/api/tasks/{task_id}/artifacts/{artifact_id}/content"
            ).raw.content
            == payload
        )

    def test_image_artifact_content_disposition_inline(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()

        png_bytes = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "demo-preview.png",
                "content_base64": base64.b64encode(png_bytes).decode("ascii"),
                "content_type": "image/png",
            },
            expect_status=201,
        ).json()["id"]

        res = self.http.get(f"/api/tasks/{task_id}/artifacts/{artifact_id}/content")
        assert res.raw.content == png_bytes
        assert res.headers["content-type"].startswith("image/png")
        disposition = res.headers["content-disposition"]
        assert disposition.startswith("inline;")
        assert "demo-preview.png" in disposition

        plain_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "notes.txt",
                "content_base64": base64.b64encode(b"hello").decode("ascii"),
                "content_type": "text/plain",
            },
            expect_status=201,
        ).json()["id"]
        plain_res = self.http.get(
            f"/api/tasks/{task_id}/artifacts/{plain_id}/content"
        )
        assert plain_res.headers["content-disposition"].startswith("attachment;")

    def test_image_artifact_inline_by_filename_extension(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()

        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "shot.JPEG",
                "content_base64": base64.b64encode(b"not-a-real-jpeg").decode("ascii"),
                "content_type": "application/octet-stream",
            },
            expect_status=201,
        ).json()["id"]

        res = self.http.get(f"/api/tasks/{task_id}/artifacts/{artifact_id}/content")
        assert res.headers["content-disposition"].startswith("inline;")
        assert res.headers["content-type"].startswith("image/jpeg")

    def test_artifact_link_and_missing(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()

        link = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "link",
                "title": "Docs",
                "content_text": "https://example.com/docs",
            },
            expect_status=201,
        ).json()
        assert link["storage_key"] is None
        assert link["byte_size"] == 0

        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "link", "title": "Broken"},
            expect_status=400,
        )

        self.http.get(f"/api/tasks/{task_id}/artifacts/99999", expect_status=404)
        self.http.delete(f"/api/tasks/{task_id}/artifacts/99999", expect_status=404)

    def test_artifact_location_crud_and_validation(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()

        body = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "location",
                "title": "Gate A",
                "content_text": '{"lat": 32.0853, "lon": 34.7818}',
            },
            expect_status=201,
        ).json()
        assert body["kind"] == "location"
        assert body["storage_key"] is None
        assert body["byte_size"] == 0
        assert body["content_type"] == "application/json"
        assert body["content_text"] == '{"lat":32.0853,"lon":34.7818}'
        artifact_id = body["id"]

        assert (
            self.http.get(
                f"/api/tasks/{task_id}/artifacts/{artifact_id}/content"
            ).raw.content
            == b'{"lat":32.0853,"lon":34.7818}'
        )

        assert (
            self.http.patch(
                f"/api/tasks/{task_id}/artifacts/{artifact_id}",
                json={"content_text": '{"lat": 31.5, "lon": 34.75}'},
            ).json()["content_text"]
            == '{"lat":31.5,"lon":34.75}'
        )

        lib = self.http.get(
            "/api/artifacts", params={"kind": "location", "limit": 10}
        ).json()
        assert lib["total"] == 1
        assert lib["items"][0]["title"] == "Gate A"
        assert lib["kind_counts"]["location"] == 1

        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "location", "title": "Missing coords"},
            expect_status=400,
        )
        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "location",
                "title": "Bad lat",
                "content_text": '{"lat": 91, "lon": 0}',
            },
            expect_status=400,
        )
        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "location",
                "title": "With blob",
                "content_text": '{"lat": 0, "lon": 0}',
                "content_base64": base64.b64encode(b"nope").decode("ascii"),
            },
            expect_status=400,
        )

    def test_link_artifact_optional_screenshot(self, tmp_path: Path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        artifact_root = tmp_path / "artifacts"
        task_id = self._create_task()

        png_bytes = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
        body = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "link",
                "title": "PR preview",
                "content_text": "https://example.com/pr/1",
                "content_base64": base64.b64encode(png_bytes).decode("ascii"),
                "content_type": "image/png",
            },
            expect_status=201,
        ).json()
        assert body["kind"] == "link"
        assert body["content_text"] == "https://example.com/pr/1"
        assert body["storage_key"]
        assert body["content_type"] == "image/png"
        assert body["byte_size"] == len(png_bytes)
        artifact_id = body["id"]

        stored = artifact_root / body["storage_key"]
        assert stored.is_file()
        assert stored.read_bytes() == png_bytes

        content = self.http.get(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}/content"
        )
        assert content.raw.content == png_bytes
        assert content.headers["content-type"].startswith("image/png")
        assert content.headers["content-disposition"].startswith("inline;")

        replaced = base64.b64encode(b"fake-jpeg-bytes").decode("ascii")
        assert (
            self.http.patch(
                f"/api/tasks/{task_id}/artifacts/{artifact_id}",
                json={"content_base64": replaced, "content_type": "image/jpeg"},
            ).json()["content_type"]
            == "image/jpeg"
        )
        assert (
            self.http.get(
                f"/api/tasks/{task_id}/artifacts/{artifact_id}/content"
            ).raw.content
            == b"fake-jpeg-bytes"
        )

        cleared_body = self.http.patch(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}",
            json={"clear_blob": True},
        ).json()
        assert cleared_body["storage_key"] is None
        assert cleared_body["byte_size"] == 0
        assert cleared_body["content_text"] == "https://example.com/pr/1"
        assert not stored.exists()
        assert (
            self.http.get(
                f"/api/tasks/{task_id}/artifacts/{artifact_id}/content"
            ).raw.content
            == b"https://example.com/pr/1"
        )

        reattach = self.http.patch(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}",
            json={
                "content_base64": base64.b64encode(png_bytes).decode("ascii"),
                "content_type": "image/png",
            },
        ).json()
        assert reattach["storage_key"]
        assert reattach["byte_size"] == len(png_bytes)

    def test_link_screenshot_rejects_non_image(self, tmp_path: Path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()

        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "link",
                "title": "Docs",
                "content_text": "https://example.com/docs",
                "content_base64": base64.b64encode(b"not-an-image").decode("ascii"),
                "content_type": "text/plain",
            },
            expect_status=400,
        )

        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "link",
                "title": "Docs",
                "content_text": "https://example.com/docs",
            },
            expect_status=201,
        ).json()["id"]

        self.http.patch(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}",
            json={
                "content_base64": base64.b64encode(b"still-not").decode("ascii"),
                "content_type": "application/pdf",
            },
            expect_status=400,
        )
        self.http.patch(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}",
            json={
                "clear_blob": True,
                "content_base64": base64.b64encode(b"x").decode(),
            },
            expect_status=400,
        )

    def test_list_accessible_artifacts_includes_owned_and_shared(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        owned_task = self._create_task()
        self.http.post(
            f"/api/tasks/{owned_task}/artifacts",
            json={"kind": "text", "title": "Owner note", "content_text": "mine"},
            expect_status=201,
        )

        alex = self.create_member(email="alex@example.com", display_name="Alex")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        other = self.http_for(self.fresh_client())
        self.login(other, email="alex@example.com", password=self.member_password)
        other_task_id = other.post(
            "/api/tasks", json={"title": "Alex task", "priority": 2}, expect_status=201
        ).json()["id"]
        other.post(
            f"/api/tasks/{other_task_id}/artifacts",
            json={"kind": "text", "title": "Private note", "content_text": "secret"},
            expect_status=201,
        )

        shared_id = self.http.post(
            "/api/tasks", json={"title": "Shared board", "priority": 2}, expect_status=201
        ).json()["id"]
        self.http.post(
            f"/api/tasks/{shared_id}/artifacts",
            json={"kind": "text", "title": "Shared note", "content_text": "visible"},
            expect_status=201,
        )
        self.http.post(
            f"/api/tasks/{shared_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        owner_body = self.http.get("/api/artifacts").json()
        assert owner_body["total"] == 2
        assert owner_body["has_more"] is False
        owner_titles = {row["title"] for row in owner_body["items"]}
        assert "Owner note" in owner_titles
        assert "Shared note" in owner_titles
        assert "Private note" not in owner_titles
        owner_row = next(r for r in owner_body["items"] if r["title"] == "Owner note")
        assert owner_row["can_modify"] is True
        assert owner_row["task_title"] == "Demo task"

        viewer_body = other.get("/api/artifacts").json()
        viewer_titles = {row["title"] for row in viewer_body["items"]}
        assert "Private note" in viewer_titles
        assert "Shared note" in viewer_titles
        assert "Owner note" not in viewer_titles
        shared_row = next(r for r in viewer_body["items"] if r["title"] == "Shared note")
        assert shared_row["can_modify"] is False
        assert shared_row["task_title"] == "Shared board"

    def test_shared_viewer_can_read_but_not_mutate_artifacts(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self._create_task()
        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Ops note", "content_text": "hello"},
            expect_status=201,
        ).json()["id"]
        assert (
            self.http.get(f"/api/tasks/{task_id}/artifacts").json()[0]["can_modify"]
            is True
        )

        alex = self._user_without_membership("alex@example.com", "Alex", "password1234")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        viewer = self.http_for(self.fresh_client())
        self.login(viewer, email="alex@example.com", password="password1234")
        assert viewer.get(f"/api/tasks/{task_id}/artifacts").json()[0]["can_modify"] is False
        assert (
            viewer.get(f"/api/tasks/{task_id}/artifacts/{artifact_id}/content").raw.content
            == b"hello"
        )
        viewer.patch(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}",
            json={"title": "Hijacked"},
            expect_status=403,
        )
        viewer.delete(f"/api/tasks/{task_id}/artifacts/{artifact_id}", expect_status=403)

    def test_shared_editor_cannot_mutate_others_artifact(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self._create_task()
        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Ops note", "content_text": "hello"},
            expect_status=201,
        ).json()["id"]

        alex = self._user_without_membership("alex@example.com", "Alex", "password1234")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )

        editor = self.http_for(self.fresh_client())
        self.login(editor, email="alex@example.com", password="password1234")
        assert editor.get(f"/api/tasks/{task_id}/artifacts").json()[0]["can_modify"] is False

        patched = editor.patch(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}",
            json={"title": "Hijacked"},
            expect_status=403,
        ).json()
        assert "uploader" in patched["detail"].lower()
        editor.delete(f"/api/tasks/{task_id}/artifacts/{artifact_id}", expect_status=403)

        own = editor.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Editor note", "content_text": "mine"},
            expect_status=201,
        ).json()
        own_id = own["id"]
        assert own["can_modify"] is True
        editor.patch(
            f"/api/tasks/{task_id}/artifacts/{own_id}",
            json={"title": "Editor note edited"},
        )
        editor.delete(f"/api/tasks/{task_id}/artifacts/{own_id}", expect_status=204)

    def test_list_accessible_artifacts_paginates_with_has_more(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()
        for i in range(5):
            self.http.post(
                f"/api/tasks/{task_id}/artifacts",
                json={"kind": "text", "title": f"Note {i}", "content_text": f"body-{i}"},
                expect_status=201,
            )

        body1 = self.http.get("/api/artifacts", params={"limit": 2, "offset": 0}).json()
        assert body1["limit"] == 2
        assert body1["offset"] == 0
        assert body1["total"] == 5
        assert body1["has_more"] is True
        assert len(body1["items"]) == 2
        assert body1["kind_counts"]["all"] == 5
        assert body1["kind_counts"]["text"] == 5

        body2 = self.http.get("/api/artifacts", params={"limit": 2, "offset": 2}).json()
        assert body2["offset"] == 2
        assert body2["has_more"] is True
        assert len(body2["items"]) == 2

        body3 = self.http.get("/api/artifacts", params={"limit": 2, "offset": 4}).json()
        assert body3["has_more"] is False
        assert len(body3["items"]) == 1

        titles = [row["title"] for row in body1["items"] + body2["items"] + body3["items"]]
        assert titles == ["Note 4", "Note 3", "Note 2", "Note 1", "Note 0"]

    def test_list_accessible_artifacts_filters_and_sorts_server_side(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        a_id = self.http.post(
            "/api/tasks", json={"title": "Alpha board", "priority": 2}, expect_status=201
        ).json()["id"]
        b_id = self.http.post(
            "/api/tasks", json={"title": "Beta board", "priority": 2}, expect_status=201
        ).json()["id"]

        self.http.post(
            f"/api/tasks/{a_id}/artifacts",
            json={"kind": "text", "title": "Zebra note", "content_text": "alpha text"},
            expect_status=201,
        )
        self.http.post(
            f"/api/tasks/{a_id}/artifacts",
            json={
                "kind": "link",
                "title": "Docs link",
                "content_text": "https://example.com/docs",
            },
            expect_status=201,
        )
        self.http.post(
            f"/api/tasks/{b_id}/artifacts",
            json={
                "kind": "file",
                "title": "Report.pdf",
                "content_base64": base64.b64encode(b"pdf").decode(),
                "content_type": "application/pdf",
            },
            expect_status=201,
        )

        kind_body = self.http.get(
            "/api/artifacts", params={"kind": "link", "limit": 10}
        ).json()
        assert kind_body["total"] == 1
        assert kind_body["items"][0]["title"] == "Docs link"
        assert kind_body["kind_counts"]["all"] == 3
        assert kind_body["kind_counts"]["link"] == 1
        assert kind_body["kind_counts"]["text"] == 1
        assert kind_body["kind_counts"]["file"] == 1

        q_body = self.http.get("/api/artifacts", params={"q": "Beta", "limit": 10}).json()
        assert q_body["total"] == 1
        assert q_body["items"][0]["title"] == "Report.pdf"

        names = [
            row["title"]
            for row in self.http.get(
                "/api/artifacts", params={"sort": "name", "limit": 10}
            ).json()["items"]
        ]
        assert names == sorted(names)

        assert self.http.get("/api/artifacts", params={"mine": True, "limit": 10}).json()[
            "total"
        ] == 3

        sizes = [
            row["byte_size"]
            for row in self.http.get(
                "/api/artifacts", params={"sort": "largest", "limit": 10}
            ).json()["items"]
        ]
        assert sizes == sorted(sizes, reverse=True)

    def test_file_artifact_heals_zero_byte_size_from_storage(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        """Rows stuck at byte_size=0 (pre-column default) heal on list/get/detail."""
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()
        payload = b"legacy-pdf-bytes"
        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={
                "kind": "file",
                "title": "Legacy.pdf",
                "content_base64": base64.b64encode(payload).decode(),
                "content_type": "application/pdf",
            },
            expect_status=201,
        ).json()["id"]

        db = self.open_db()
        try:
            row = db.get(Artifact, artifact_id)
            assert row is not None
            row.byte_size = 0
            db.commit()
        finally:
            db.close()

        assert (
            self.http.get(f"/api/tasks/{task_id}/artifacts").json()[0]["byte_size"]
            == len(payload)
        )

        db = self.open_db()
        try:
            assert db.get(Artifact, artifact_id).byte_size == len(payload)
            db.get(Artifact, artifact_id).byte_size = 0
            db.commit()
        finally:
            db.close()

        assert (
            self.http.get(f"/api/tasks/{task_id}/artifacts/{artifact_id}").json()[
                "byte_size"
            ]
            == len(payload)
        )

        db = self.open_db()
        try:
            db.get(Artifact, artifact_id).byte_size = 0
            db.commit()
        finally:
            db.close()

        assert (
            self.http.get(f"/api/tasks/{task_id}").json()["artifacts"][0]["byte_size"]
            == len(payload)
        )

        db = self.open_db()
        try:
            db.get(Artifact, artifact_id).byte_size = 0
            db.commit()
        finally:
            db.close()

        assert (
            self.http.get("/api/artifacts", params={"kind": "file"}).json()["items"][0][
                "byte_size"
            ]
            == len(payload)
        )