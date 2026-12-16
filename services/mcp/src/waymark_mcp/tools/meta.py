"""Auth / identity tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark_mcp.http_gateway import HttpGateway
from waymark_mcp.tools.tool_errors import call_or_error


class MetaTools:
    def __init__(self, http: HttpGateway) -> None:
        self._http = http

    def register(self, server: MCPServer) -> None:
        server.add_tool(
            self.whoami,
            name="whoami",
            description="Return the authenticated principal (GET /api/auth/me).",
        )

    def whoami(self) -> Any:
        return call_or_error(lambda: self._http.get("/api/auth/me"))
