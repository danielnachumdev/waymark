"""Build id resolution + ``X-Waymark-Build`` on API responses."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from tests.unit.base import ApiTestCase
from waymark.build_id import normalize_build_id, read_build_id_file, resolve_build_id
from waymark.build_middleware import BuildIdMiddleware
from waymark.config import get_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_normalize_rejects_unsafe_or_empty() -> None:
    assert normalize_build_id(None) is None
    assert normalize_build_id("") is None
    assert normalize_build_id("  ") is None
    assert normalize_build_id("a\nb") is None
    assert normalize_build_id("ok-sha.1_2") == "ok-sha.1_2"


def test_resolve_prefers_env_over_file(tmp_path: Path) -> None:
    path = tmp_path / "WAYMARK_BUILD_ID"
    path.write_text("from-file", encoding="utf-8")
    assert resolve_build_id(env_value="from-env", file_path=path) == "from-env"
    assert resolve_build_id(env_value="", file_path=path) == "from-file"
    assert resolve_build_id(env_value="", file_path=tmp_path / "missing") is None


def test_read_build_id_file(tmp_path: Path) -> None:
    path = tmp_path / "id"
    path.write_text("abc123\n", encoding="utf-8")
    assert read_build_id_file(path) == "abc123"


class TestBuildIdHttpHeader(ApiTestCase):
    """HTTP header / health payload behavior for build id."""

    def test_health_carries_build_header(self, tmp_path, monkeypatch) -> None:
        self.boot_client(
            tmp_path, monkeypatch, extra_env={"WAYMARK_BUILD_ID": "deadbeefcafebabe"}
        )
        res = self.http.get("/api/health")
        assert res.headers["X-Waymark-Build"] == "deadbeefcafebabe"
        assert res.json()["build_id"] == "deadbeefcafebabe"

    def test_no_header_without_build_id(self, tmp_path, monkeypatch) -> None:
        monkeypatch.delenv("WAYMARK_BUILD_ID", raising=False)
        self.boot_client(tmp_path, monkeypatch)
        res = self.http.get("/api/health")
        assert "X-Waymark-Build" not in res.headers
        assert "build_id" not in res.json()


def test_non_http_scope_passthrough() -> None:
    calls: list[str] = []

    async def inner(scope, receive, send):
        calls.append(scope["type"])

    mw = BuildIdMiddleware(inner, build_id="abc")
    asyncio.run(mw({"type": "lifespan"}, None, None))  # type: ignore[arg-type]
    assert calls == ["lifespan"]
