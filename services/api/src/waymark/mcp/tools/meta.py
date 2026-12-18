"""Auth / identity MCP tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark.mcp.principal_session import with_principal
from waymark.mcp.tool_errors import run_tool


class MetaTools:
    def register(self, server: MCPServer) -> None:
        server.add_tool(
            self.whoami,
            name="whoami",
            description="Return the authenticated principal (same as GET /api/auth/me).",
        )

    def whoami(self) -> Any:
        return run_tool(
            "whoami",
            lambda: with_principal(
                None,
                lambda s: {
                    "id": s.principal.user.id,
                    "email": s.principal.user.email,
                    "display_name": s.principal.user.display_name,
                },
            ),
        )
