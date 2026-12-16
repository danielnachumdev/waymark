"""Unified activity feed + comment artifact attachments."""

from __future__ import annotations

import base64
import json

from tests.unit.base import ApiTestCase


class TestTaskActivity(ApiTestCase):
    def test_description_field_and_activity_feed(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task = self.http.post(
            "/api/tasks",
            json={"title": "Activity demo", "description": "Primary notes"},
            expect_status=201,
        ).json()
        assert task["description"] == "Primary notes"
        assert "body" not in task

        patched = self.http.patch(
            f"/api/tasks/{task['id']}",
            json={"description": "Updated notes"},
        )
        assert patched.json()["description"] == "Updated notes"

        comment = self.http.post(
            f"/api/tasks/{task['id']}/comments",
            json={"body": "Hello timeline"},
            expect_status=201,
        )
        assert comment.json()["author_label"]
        assert comment.json()["attachments"] == []

        body = self.http.get(
            f"/api/tasks/{task['id']}/activity",
            params={"order": "desc"},
        ).json()
        assert body["order"] == "desc"
        kinds = [item["kind"] for item in body["items"]]
        assert "comment" in kinds
        assert "event" in kinds
        assert all(item["actor"]["label"] for item in body["items"])
        event_types = [
            item["event"]["type"]
            for item in body["items"]
            if item["kind"] == "event" and item["event"]
        ]
        assert "commented" not in event_types

        asc = self.http.get(
            f"/api/tasks/{task['id']}/activity",
            params={"order": "asc"},
        ).json()
        assert asc["order"] == "asc"
        assert [i["id"] for i in asc["items"]] == list(
            reversed([i["id"] for i in body["items"]])
        )

    def test_comment_artifact_attachment_inline(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task = self.http.post(
            "/api/tasks", json={"title": "Attach demo"}, expect_status=201
        ).json()
        payload = base64.b64encode(b"hello-file").decode("ascii")
        comment = self.http.post(
            f"/api/tasks/{task['id']}/comments",
            json={
                "body": "See file",
                "attachments": [
                    {
                        "kind": "file",
                        "title": "note.txt",
                        "content_base64": payload,
                        "content_type": "text/plain",
                    }
                ],
            },
            expect_status=201,
        ).json()
        assert len(comment["attachments"]) == 1
        assert comment["attachments"][0]["title"] == "note.txt"

        feed = self.http.get(f"/api/tasks/{task['id']}/activity").json()
        comment_rows = [i for i in feed["items"] if i["kind"] == "comment"]
        assert len(comment_rows) == 1
        assert len(comment_rows[0]["comment"]["attachments"]) == 1
        event_types = [
            i["event"]["type"] for i in feed["items"] if i["kind"] == "event" and i["event"]
        ]
        assert "artifact_added" not in event_types

        multi = self.http.post(
            f"/api/tasks/{task['id']}/comments",
            json={
                "body": "",
                "attachments": [
                    {
                        "kind": "file",
                        "title": "a.txt",
                        "content_base64": payload,
                        "content_type": "text/plain",
                    },
                    {
                        "kind": "file",
                        "title": "b.txt",
                        "content_base64": payload,
                        "content_type": "text/plain",
                    },
                ],
            },
            expect_status=201,
        )
        assert len(multi.json()["attachments"]) == 2
        assert multi.json()["body"] == ""

        self.http.post(
            f"/api/tasks/{task['id']}/comments",
            json={"body": "", "attachments": []},
            expect_status=422,
        )

        self.http.post(
            f"/api/tasks/{task['id']}/artifacts",
            json={"kind": "text", "title": "Loose note", "content_text": "hi"},
            expect_status=201,
        )
        feed2 = self.http.get(f"/api/tasks/{task['id']}/activity").json()
        event_types2 = [
            i["event"]["type"] for i in feed2["items"] if i["kind"] == "event" and i["event"]
        ]
        assert "artifact_added" in event_types2

    def test_share_activity_enriches_display_name(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task = self.http.post(
            "/api/tasks", json={"title": "Share activity"}, expect_status=201
        ).json()
        sharee = self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex Friend",
            password=self.default_password,
        )
        self.http.post(
            f"/api/tasks/{task['id']}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
            expect_status=201,
        )

        self.http.patch(
            f"/api/me/collaborators/{sharee['id']}",
            json={"nickname": "Al"},
        )

        feed = self.http.get(f"/api/tasks/{task['id']}/activity").json()
        shared = next(
            i
            for i in feed["items"]
            if i["kind"] == "event" and i["event"] and i["event"]["type"] == "shared"
        )
        payload = json.loads(shared["event"]["payload_json"])
        assert payload["user_id"] == sharee["id"]
        assert payload["role"] == "commentor"
        assert payload["display_name"] == "Alex Friend"
        assert payload["nickname"] == "Al"
        assert payload["email"] == "alex@example.com"