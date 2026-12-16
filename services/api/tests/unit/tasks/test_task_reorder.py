from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.models import Task


class TestTaskReorder(ApiTestCase):
    def _create(self, title: str, **extra: object) -> dict:
        return self.http.post(
            "/api/tasks", json={"title": title, **extra}, expect_status=201
        ).json()

    def test_create_appends_increasing_ranks(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        a = self._create("A")
        b = self._create("B")
        c = self._create("C")
        assert a["rank"] < b["rank"] < c["rank"]
        listed = self.http.get("/api/tasks").json()
        assert [t["id"] for t in listed] == [a["id"], b["id"], c["id"]]

    def test_reorder_before_after_and_end(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        a = self._create("A")
        b = self._create("B")
        c = self._create("C")

        res = self.http.post(
            f"/api/tasks/{c['id']}/reorder", json={"before_task_id": a["id"]}
        )
        assert res.json()["rank"] < a["rank"]

        listed = [t["id"] for t in self.http.get("/api/tasks").json()]
        assert listed == [c["id"], a["id"], b["id"]]

        self.http.post(
            f"/api/tasks/{a['id']}/reorder", json={"after_task_id": b["id"]}
        )
        listed = [t["id"] for t in self.http.get("/api/tasks").json()]
        assert listed == [c["id"], b["id"], a["id"]]

        self.http.post(f"/api/tasks/{c['id']}/reorder", json={})
        listed = [t["id"] for t in self.http.get("/api/tasks").json()]
        assert listed == [b["id"], a["id"], c["id"]]

        detail = self.http.get(f"/api/tasks/{c['id']}").json()
        assert any(e["type"] == "reordered" for e in detail["events"])

    def test_reorder_rejects_both_anchors_and_self(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        root = self._create("Root")
        other_root = self._create("Other")

        self.http.post(
            f"/api/tasks/{root['id']}/reorder",
            json={"before_task_id": other_root["id"], "after_task_id": other_root["id"]},
            expect_status=422,
        )

        self.http.post(
            f"/api/tasks/{root['id']}/reorder",
            json={"before_task_id": root["id"]},
            expect_status=400,
        )

    def test_reorder_child_before_unrelated_root(
        self, tmp_path, monkeypatch
    ) -> None:
        """Rank is owner-global: a child may sit before a root with a different parent."""
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        parent = self._create("Parent")
        child = self._create("Child", parent_task_id=parent["id"])
        root = self._create("Root")

        res = self.http.post(
            f"/api/tasks/{child['id']}/reorder",
            json={"before_task_id": root["id"]},
        )
        assert res.json()["rank"] < root["rank"]

        listed = [t["id"] for t in self.http.get("/api/tasks").json()]
        assert listed.index(child["id"]) < listed.index(root["id"])
        assert listed == [parent["id"], child["id"], root["id"]]

    def test_list_order_follows_global_rank_across_parents(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        parent = self._create("Parent")
        child = self._create("Child", parent_task_id=parent["id"])
        root = self._create("Root")

        self.http.post(
            f"/api/tasks/{child['id']}/reorder",
            json={"before_task_id": parent["id"]},
        )
        self.http.post(
            f"/api/tasks/{root['id']}/reorder",
            json={"after_task_id": child["id"]},
        )

        listed = self.http.get("/api/tasks").json()
        assert [t["id"] for t in listed] == [child["id"], root["id"], parent["id"]]
        ranks = [t["rank"] for t in listed]
        assert ranks == sorted(ranks)

    def test_reorder_subtasks_sort_by_global_rank_in_detail(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        parent = self._create("Parent")
        a = self._create("Sub A", parent_task_id=parent["id"])
        b = self._create("Sub B", parent_task_id=parent["id"])
        c = self._create("Sub C", parent_task_id=parent["id"])

        self.http.post(f"/api/tasks/{c['id']}/reorder", json={"before_task_id": a["id"]})
        detail = self.http.get(f"/api/tasks/{parent['id']}").json()
        assert [t["id"] for t in detail["children"]] == [c["id"], a["id"], b["id"]]

    def test_create_subtask_appends_on_owner_queue(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        parent = self._create("Parent")
        root = self._create("Root")
        child = self._create("Child", parent_task_id=parent["id"])
        assert parent["rank"] < root["rank"] < child["rank"]
        listed = [t["id"] for t in self.http.get("/api/tasks").json()]
        assert listed == [parent["id"], root["id"], child["id"]]

    def test_reorder_rebalances_when_gap_collapses(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        a = self._create("A")
        b = self._create("B")
        c = self._create("C")

        db = self.open_db()
        try:
            for public_id, rank in ((a["id"], 1.0), (b["id"], 1.0 + 1e-9), (c["id"], 2.0)):
                task = db.scalar(select(Task).where(Task.public_id == public_id))
                assert task is not None
                task.rank = rank
            db.commit()
        finally:
            db.close()

        self.http.post(
            f"/api/tasks/{c['id']}/reorder", json={"after_task_id": a["id"]}
        )
        listed = self.http.get("/api/tasks").json()
        ranks = [t["rank"] for t in listed]
        assert ranks == sorted(ranks)
        assert len(set(ranks)) == 3
        assert [t["id"] for t in listed] == [a["id"], c["id"], b["id"]]

    def test_inbox_follows_rank_order(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, _ = self.mint_api_token(user_id=user["id"])
        headers = self.bearer(raw)
        a = self._create("A", priority=4)
        b = self._create("B", priority=1)
        self.http.post(f"/api/tasks/{b['id']}/reorder", json={"before_task_id": a["id"]})
        ids = [t["id"] for t in self.http.get("/api/tasks/inbox", headers=headers).json()]
        assert ids.index(b["id"]) < ids.index(a["id"])