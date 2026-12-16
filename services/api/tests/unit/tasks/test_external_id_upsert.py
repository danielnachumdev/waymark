from tests.unit.base import ApiTestCase


class TestExternalIdUpsert(ApiTestCase):
    def test_create_with_same_external_id_is_idempotent(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        payload = {
            "title": "WhatsApp follow-up",
            "priority": 2,
            "external_id": "wa:chat-demo:msg-001",
            "description": "From demo chat bot",
        }

        first = self.http.post("/api/tasks", json=payload, expect_status=201)
        first_body = first.json()
        assert first_body["external_id"] == "wa:chat-demo:msg-001"
        task_id = first_body["id"]

        second = self.http.post(
            "/api/tasks",
            json={
                **payload,
                "title": "Different title should not create a duplicate",
                "description": "retry",
            },
        )
        second_body = second.json()
        assert second_body["id"] == task_id
        assert second_body["title"] == "WhatsApp follow-up"
        assert second_body["external_id"] == "wa:chat-demo:msg-001"

        assert len(self.http.get("/api/tasks").json()) == 1

    def test_agent_token_upsert_by_external_id(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, _token_id = self.mint_api_token(user_id=user["id"], name="chat-bot")
        headers = self.bearer(raw)
        payload = {
            "title": "Agent idempotent create",
            "priority": 1,
            "external_id": "agent:run-demo:item-42",
        }

        first = self.http.post(
            "/api/tasks", json=payload, headers=headers, expect_status=201
        )
        second = self.http.post("/api/tasks", json=payload, headers=headers)
        assert second.json()["id"] == first.json()["id"]

    def test_external_id_unique_per_owner_only(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.post(
            "/api/tasks",
            json={"title": "Owner A", "external_id": "shared-key"},
            expect_status=201,
        )

        other_id = self.http.post(
            "/api/tasks", json={"title": "Other task"}, expect_status=201
        ).json()["id"]

        self.http.patch(
            f"/api/tasks/{other_id}",
            json={"external_id": "shared-key"},
            expect_status=409,
        )

    def test_create_without_external_id_still_creates_distinct_tasks(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        a = self.http.post("/api/tasks", json={"title": "One"}, expect_status=201)
        b = self.http.post("/api/tasks", json={"title": "One"}, expect_status=201)
        assert a.json()["id"] != b.json()["id"]
        assert a.json()["external_id"] is None

    def test_create_retries_when_owner_task_number_collides(
        self, tmp_path, monkeypatch
    ) -> None:
        """Unique race on owner_task_number should retry instead of hard 409."""
        from waymark.api.tasks.personal_task_number_allocator import (
            PersonalTaskNumberAllocator,
        )

        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        colliding_number = self.http.post(
            "/api/tasks", json={"title": "Seed"}, expect_status=201
        ).json()["number"]

        real_next = PersonalTaskNumberAllocator.next_number
        calls = {"n": 0}

        def flaky_next(self: PersonalTaskNumberAllocator, user_id: int) -> int:
            calls["n"] += 1
            if calls["n"] == 1:
                return colliding_number
            return real_next(self, user_id)

        monkeypatch.setattr(PersonalTaskNumberAllocator, "next_number", flaky_next)

        created = self.http.post(
            "/api/tasks", json={"title": "After collision"}, expect_status=201
        )
        assert created.json()["number"] != colliding_number
        assert calls["n"] >= 2