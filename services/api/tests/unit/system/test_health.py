from tests.unit.base import ApiTestCase


class TestHealth(ApiTestCase):
    def test_health(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        body = self.http.get("/api/health").json()
        assert body["status"] == "ok"
        assert "version" in body