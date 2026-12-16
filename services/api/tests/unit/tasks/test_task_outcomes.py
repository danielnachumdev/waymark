from tests.unit.base import ApiTestCase
from waymark.task_outcomes import OutcomeSchemaValidator

DEMO_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "minLength": 1},
        "score": {"type": "integer", "minimum": 0, "maximum": 100},
    },
    "required": ["summary", "score"],
    "additionalProperties": False,
}


class TestOutcomeSchemaValidator:
    def test_outcome_schema_validator_accepts_valid_instance(self) -> None:
        OutcomeSchemaValidator().validate(
            DEMO_SCHEMA, {"summary": "shipped demo-api", "score": 90}
        )

    def test_outcome_schema_validator_rejects_missing_required(self) -> None:
        try:
            OutcomeSchemaValidator().validate(DEMO_SCHEMA, {"summary": "incomplete"})
            raise AssertionError("expected ValueError")
        except ValueError as exc:
            assert "score" in str(exc)


class TestTaskOutcomes(ApiTestCase):
    def test_done_requires_artifact_when_configured(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={
                "title": "Needs artifact",
                "require_artifact_on_done": True,
            },
            expect_status=201,
        )
        task_id = created.json()["id"]
        assert created.json()["require_artifact_on_done"] is True

        missing = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "done"}, expect_status=400
        )
        assert "Artifact required" in missing.json()["detail"]

        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Demo note", "content_text": "finished"},
            expect_status=201,
        )

        ok = self.http.post(f"/api/tasks/{task_id}/status", json={"status": "done"})
        assert ok.json()["status"] == "done"

    def test_done_requires_outcome_matching_schema(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={
                "title": "Needs structured outcome",
                "outcome_schema": DEMO_SCHEMA,
            },
            expect_status=201,
        )
        task_id = created.json()["id"]
        assert created.json()["outcome_schema_json"] is not None

        missing = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "done"}, expect_status=400
        )
        assert "Outcome required" in missing.json()["detail"]

        invalid = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "done", "outcome": {"summary": "only"}},
            expect_status=400,
        )
        assert "Outcome does not match schema" in invalid.json()["detail"]

        ok = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={
                "status": "done",
                "outcome": {"summary": "demo-api deployed", "score": 88},
            },
        )
        body = ok.json()
        assert body["status"] == "done"
        assert body["outcome_json"] is not None
        assert "demo-api deployed" in body["outcome_json"]
        assert '"score":88' in body["outcome_json"]

    def test_outcome_config_update_and_clear(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Configure later"}, expect_status=201
        ).json()["id"]

        patched = self.http.patch(
            f"/api/tasks/{task_id}",
            json={
                "require_artifact_on_done": True,
                "outcome_schema": DEMO_SCHEMA,
            },
        )
        assert patched.json()["require_artifact_on_done"] is True
        assert patched.json()["outcome_schema_json"] is not None

        cleared = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"clear_outcome_schema": True, "require_artifact_on_done": False},
        )
        assert cleared.json()["require_artifact_on_done"] is False
        assert cleared.json()["outcome_schema_json"] is None

    def test_done_without_requirements_still_works(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Simple done"}, expect_status=201
        ).json()["id"]
        ok = self.http.post(f"/api/tasks/{task_id}/status", json={"status": "done"})
        assert ok.json()["outcome_json"] is None