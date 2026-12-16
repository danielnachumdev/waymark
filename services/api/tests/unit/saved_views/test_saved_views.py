from tests.unit.base import ApiTestCase


class TestSavedViews(ApiTestCase):
    def test_saved_views_crud(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        assert self.http.get("/api/saved-views").json() == []

        body = self.http.post(
            "/api/saved-views",
            json={
                "name": "My open queue",
                "filter_key": "my_open",
                "query": "ship",
                "position": 1,
            },
            expect_status=201,
        ).json()
        assert body["name"] == "My open queue"
        assert body["filter_key"] == "my_open"
        assert body["query"] == "ship"
        assert body["position"] == 1
        view_id = body["id"]

        assert len(self.http.get("/api/saved-views").json()) == 1
        assert self.http.get("/api/saved-views").json()[0]["id"] == view_id

        self.http.post(
            "/api/saved-views",
            json={"name": "My open queue", "filter_key": "due_soon"},
            expect_status=409,
        )

        self.http.post(
            "/api/saved-views",
            json={"name": "Weird", "filter_key": "not_a_filter"},
            expect_status=400,
        )

        patched = self.http.patch(
            f"/api/saved-views/{view_id}",
            json={"name": "Due soon", "filter_key": "due_soon", "query": ""},
        ).json()
        assert patched["name"] == "Due soon"
        assert patched["filter_key"] == "due_soon"
        assert patched["query"] == ""

        self.http.delete(f"/api/saved-views/{view_id}", expect_status=204)
        assert self.http.get("/api/saved-views").json() == []

    def test_saved_views_require_auth(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.get("/api/saved-views", expect_status=401)
        self.http.post(
            "/api/saved-views",
            json={"name": "x", "filter_key": "active"},
            expect_status=401,
        )

    def test_saved_views_accept_private_and_shared_filters(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        for key, name in (("private", "Private only"), ("shared", "Shared only")):
            created = self.http.post(
                "/api/saved-views",
                json={"name": name, "filter_key": key, "query": ""},
                expect_status=201,
            ).json()
            assert created["filter_key"] == key