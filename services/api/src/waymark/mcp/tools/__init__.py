"""MCP tool registrars for the hosted Waymark server."""

from mcp.server.mcpserver import MCPServer

from waymark.mcp.tools.artifacts import ArtifactTools
from waymark.mcp.tools.claims import ClaimTools
from waymark.mcp.tools.comments import CommentTools
from waymark.mcp.tools.meta import MetaTools
from waymark.mcp.tools.tasks import TaskTools


def register_all(server: MCPServer) -> None:
    MetaTools().register(server)
    TaskTools().register(server)
    ClaimTools().register(server)
    CommentTools().register(server)
    ArtifactTools().register(server)


__all__ = ["register_all"]
