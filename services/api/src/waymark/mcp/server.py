"""Hosted MCPServer factory (Streamable HTTP)."""

from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from pydantic import AnyHttpUrl
from starlette.applications import Starlette

from waymark.config import Settings, get_settings
from waymark.mcp.auth import token_verifier
from waymark.mcp.tools import register_all


class WaymarkHostedMcp:
    """Owns MCPServer + Streamable HTTP ASGI app for mounting on FastAPI."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        resource = self._settings.mcp_resource_url.rstrip("/")
        self._mcp = MCPServer(
            name="waymark",
            version=self._settings.running_version,
            instructions=(
                "Waymark task ledger MCP. Authenticate with a Bearer API token. "
                "Mutating task tools require an active claim/lease for agent tokens."
            ),
            token_verifier=token_verifier(),
            auth=AuthSettings(
                issuer_url=AnyHttpUrl(self._settings.mcp_issuer_url),
                resource_server_url=AnyHttpUrl(resource),
                required_scopes=None,
                validate_token_resource=False,
            ),
        )
        register_all(self._mcp)
        self._http_app = self._mcp.streamable_http_app(
            streamable_http_path="/mcp",
            host="0.0.0.0",
        )

    @property
    def mcp(self) -> MCPServer:
        return self._mcp

    @property
    def http_app(self) -> Starlette:
        return self._http_app

    @property
    def session_manager(self):
        return self._mcp.session_manager
