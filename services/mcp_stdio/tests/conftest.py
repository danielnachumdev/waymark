"""Shared fixtures for waymark-mcp tests."""

import pytest

from waymark_mcp.config import Settings
from waymark_mcp.http_gateway import HttpGateway
from waymark_mcp.server import WaymarkMcpServer


@pytest.fixture
def settings() -> Settings:
    return Settings(api_url="http://waymark.test", api_token="dkt_test_token")


@pytest.fixture
def gateway(settings: Settings) -> HttpGateway:
    return HttpGateway(settings.api_url, settings.api_token)


@pytest.fixture
def mcp_app(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> WaymarkMcpServer:
    """Server with tools registered; HTTP calls mocked per test."""
    return WaymarkMcpServer(settings)
