"""MCP tool registrars (one cluster per module)."""

from mcp.server.mcpserver import MCPServer

from waymark_mcp.http_gateway import HttpGateway
from waymark_mcp.tools.artifacts import ArtifactTools
from waymark_mcp.tools.claims import ClaimTools
from waymark_mcp.tools.comments import CommentTools
from waymark_mcp.tools.meta import MetaTools
from waymark_mcp.tools.tasks import TaskTools


def register_all(server: MCPServer, http: HttpGateway) -> None:
    MetaTools(http).register(server)
    TaskTools(http).register(server)
    ClaimTools(http).register(server)
    CommentTools(http).register(server)
    ArtifactTools(http).register(server)


__all__ = ["register_all"]
