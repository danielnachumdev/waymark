"""MCP server factory: stdio transport + Waymark REST tools."""

from mcp.server.mcpserver import MCPServer

from waymark_mcp.config import Settings
from waymark_mcp.http_gateway import HttpGateway
from waymark_mcp.tools import register_all


class WaymarkMcpServer:
    """Owns HttpGateway + MCPServer; call ``run()`` for stdio."""

    def __init__(self, settings: Settings) -> None:
        self._http = HttpGateway(settings.api_url, settings.api_token)
        self._mcp = MCPServer(
            name="waymark",
            title="Waymark",
            description=(
                "Agent tools for Waymark task management via the REST API. "
                "Authenticate with WAYMARK_API_TOKEN. Mutating task tools require "
                "an active claim/lease for Bearer tokens."
            ),
            instructions=(
                "Typical agent flow: list_inbox or list_tasks → claim_task → "
                "update_task / set_task_status / add_comment / create_artifact → "
                "heartbeat_task while working → release_task when done. "
                "Use whoami to verify the token."
            ),
            version="0.1.0",
        )
        register_all(self._mcp, self._http)

    @property
    def mcp(self) -> MCPServer:
        return self._mcp

    def run(self) -> None:
        try:
            self._mcp.run(transport="stdio")
        finally:
            self._http.close()
