import httpx

from tests.unit.base import ApiTestCase
from waymark import __version__
from waymark.api.version.version_api import version_api
from waymark.config import get_settings
from waymark.version_check import VersionCheckService


class _FailingGateway:
    def get_latest_release(self) -> dict:
        raise httpx.ConnectError("offline")


def test_running_version_falls_back_to_package() -> None:
    get_settings.cache_clear()
    assert get_settings().waymark_version == ""
    assert get_settings().running_version == __version__


def test_running_version_prefers_baked_env(monkeypatch) -> None:
    monkeypatch.setenv("WAYMARK_VERSION", "0.2.11")
    get_settings.cache_clear()
    assert get_settings().running_version == "0.2.11"


class TestRuntimeVersionApi(ApiTestCase):
    def test_health_reports_baked_version(self, tmp_path, monkeypatch) -> None:
        self.boot_client(
            tmp_path, monkeypatch, extra_env={"WAYMARK_VERSION": "0.2.11"}
        )
        assert self.http.get("/api/health").json() == {
            "status": "ok",
            "version": "0.2.11",
        }

    def test_health_reports_package_version_without_bake(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        assert self.http.get("/api/health").json() == {
            "status": "ok",
            "version": __version__,
        }

    def test_version_api_reports_baked_running_version(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(
            tmp_path, monkeypatch, extra_env={"WAYMARK_VERSION": "0.2.11"}
        )
        get_settings.cache_clear()
        previous = version_api._service
        version_api._service = VersionCheckService(
            _FailingGateway(),  # type: ignore[arg-type]
            running_version=get_settings().running_version,
        )
        try:
            body = self.http.get("/api/version").json()
            assert body["version"] == "0.2.11"
            assert body["update_available"] is False
            assert body["latest_version"] is None
        finally:
            version_api._service = previous