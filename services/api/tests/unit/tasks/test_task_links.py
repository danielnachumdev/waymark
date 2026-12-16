from tests.unit.base import ApiTestCase


class TestTaskLinks(ApiTestCase):
    def _create_task(self, title: str) -> int:
        return self.http.post(
            "/api/tasks", json={"title": title, "priority": 2}, expect_status=201
        ).json()["id"]

    def test_task_links_crud_and_events(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        a = self._create_task("Alpha")
        b = self._create_task("Beta")

        link = self.http.post(
            f"/api/tasks/{a}/links",
            json={"to_task_id": b, "kind": "blocks"},
            expect_status=201,
        ).json()
        assert link["from_task_id"] == a
        assert link["to_task_id"] == b
        assert link["kind"] == "blocks"
        link_id = link["id"]

        assert len(self.http.get(f"/api/tasks/{a}/links").json()) == 1

        body_a = self.http.get(f"/api/tasks/{a}").json()
        assert len(body_a["links"]) == 1
        assert body_a["links"][0]["kind"] == "blocks"
        assert any(e["type"] == "linked" for e in body_a["events"])

        detail_b = self.http.get(f"/api/tasks/{b}").json()
        assert any(e["type"] == "linked" for e in detail_b["events"])
        assert len(detail_b["links"]) == 1

        self.http.post(
            f"/api/tasks/{a}/links",
            json={"to_task_id": b, "kind": "blocks"},
            expect_status=409,
        )

        self.http.post(
            f"/api/tasks/{a}/links",
            json={"to_task_id": b, "kind": "related"},
            expect_status=201,
        )

        self.http.delete(f"/api/tasks/{a}/links/{link_id}", expect_status=204)

        after = self.http.get(f"/api/tasks/{a}").json()
        kinds = {link["kind"] for link in after["links"]}
        assert kinds == {"related"}
        assert any(e["type"] == "unlinked" for e in after["events"])

    def test_task_links_reject_self_and_missing(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        a = self._create_task("Solo")

        self.http.post(
            f"/api/tasks/{a}/links",
            json={"to_task_id": a, "kind": "related"},
            expect_status=400,
        )

        self.http.post(
            f"/api/tasks/{a}/links",
            json={
                "to_task_id": "00000000-0000-4000-8000-000000000999",
                "kind": "duplicate_of",
            },
            expect_status=404,
        )

        self.http.delete(f"/api/tasks/{a}/links/99999", expect_status=404)