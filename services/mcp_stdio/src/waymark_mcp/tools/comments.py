"""Task comment tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark_mcp.http_gateway import HttpGateway
from waymark_mcp.tools.tool_errors import call_or_error, wrap_list


class CommentTools:
    def __init__(self, http: HttpGateway) -> None:
        self._http = http

    def register(self, server: MCPServer) -> None:
        server.add_tool(
            self.list_comments,
            name="list_comments",
            description="List comments on a task (GET /api/tasks/{task_id}/comments).",
        )
        server.add_tool(
            self.add_comment,
            name="add_comment",
            description=(
                "Add a comment (POST /api/tasks/{task_id}/comments). "
                "Body text required unless attachments are used via REST; MCP v1 "
                "sends body only."
            ),
        )
        server.add_tool(
            self.update_comment,
            name="update_comment",
            description=(
                "Edit own comment (PATCH /api/tasks/{task_id}/comments/{comment_id})."
            ),
        )
        server.add_tool(
            self.delete_comment,
            name="delete_comment",
            description=(
                "Delete own comment (DELETE /api/tasks/{task_id}/comments/{comment_id})."
            ),
        )

    def list_comments(self, task_id: str) -> Any:
        return wrap_list(
            call_or_error(
                lambda: self._http.get(f"/api/tasks/{task_id}/comments")
            )
        )

    def add_comment(self, task_id: str, body: str) -> Any:
        return call_or_error(
            lambda: self._http.post(
                f"/api/tasks/{task_id}/comments",
                json={"body": body},
            )
        )

    def update_comment(self, task_id: str, comment_id: int, body: str) -> Any:
        return call_or_error(
            lambda: self._http.patch(
                f"/api/tasks/{task_id}/comments/{comment_id}",
                json={"body": body},
            )
        )

    def delete_comment(self, task_id: str, comment_id: int) -> Any:
        return call_or_error(
            lambda: self._http.delete(
                f"/api/tasks/{task_id}/comments/{comment_id}"
            )
        )
