from tests.unit.base import ApiTestCase
from waymark.api.version.version_api import version_api
from waymark.version_check import VersionStatus


class _StubService:
    def __init__(self, status: VersionStatus) -> None:
        self._fixed = status

    def status(self) -> VersionStatus:
        return self._fixed


def _with_stub(status: VersionStatus):
    previous = version_api._service
    version_api._service = _StubService(status)  # type: ignore[assignment]
    try:
        yield
    finally:
        version_api._service = previous


class TestVersionApi(ApiTestCase):
    def test_version_endpoint_returns_status(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        status = VersionStatus(
            version="0.1.0",
            latest_version="0.2.0",
            update_available=True,
            release_url="https://github.com/demo/waymark/releases/tag/v0.2.0",
        )
        gen = _with_stub(status)
        next(gen)
        try:
            assert self.http.get("/api/version").json() == {
                "version": "0.1.0",
                "latest_version": "0.2.0",
                "update_available": True,
                "release_url": "https://github.com/demo/waymark/releases/tag/v0.2.0",
            }
        finally:
            gen.close()

    def test_version_endpoint_fails_soft_when_latest_unknown(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        status = VersionStatus(
            version="0.1.0",
            latest_version=None,
            update_available=False,
            release_url=None,
        )
        gen = _with_stub(status)
        next(gen)
        try:
            body = self.http.get("/api/version").json()
            assert body["version"] == "0.1.0"
            assert body["update_available"] is False
            assert body["latest_version"] is None
        finally:
            gen.close()