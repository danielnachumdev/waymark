"""Cleanup: updated-event payloads use description, not body."""

from __future__ import annotations

import json

from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.legacy.task_event_payload_rewriter import task_event_payload_rewriter
from waymark.models import TaskEvent


class TestCleanupBodyPayloads(ApiTestCase):
    def test_updated_events_store_description_not_body(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task = self.http.post(
            "/api/tasks",
            json={"title": "Cleanup payload", "description": "v1"},
            expect_status=201,
        ).json()
        self.http.patch(
            f"/api/tasks/{task['id']}",
            json={"description": "v2"},
        )

        db = self.open_db()
        try:
            events = db.scalars(select(TaskEvent).where(TaskEvent.type == "updated")).all()
            assert events
            for event in events:
                assert event.payload_json
                payload = json.loads(event.payload_json)
                assert "body" not in payload
                assert "description" in payload
        finally:
            db.close()

    def test_task_create_rejects_legacy_body_field(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.post(
            "/api/tasks",
            json={"title": "nope", "body": "legacy"},
            expect_status=422,
        )


def test_payload_rewriter_renames_body_key() -> None:
    raw = json.dumps({"body": True, "priority": 2})
    out = task_event_payload_rewriter.rename_key(
        raw, from_key="body", to_key="description"
    )
    assert out is not None
    assert json.loads(out) == {"description": True, "priority": 2}
    assert (
        task_event_payload_rewriter.rename_key(
            json.dumps({"priority": 1}), from_key="body", to_key="description"
        )
        is None
    )