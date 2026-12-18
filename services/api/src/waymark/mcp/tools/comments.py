"""Task comment MCP tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark.api.task_comments.task_comment_service import TaskCommentService
from waymark.mcp.principal_session import PrincipalSession, with_principal
from waymark.mcp.tool_errors import dump_model, run_tool, wrap_list
from waymark.schemas.notifications import TaskCommentIn


class CommentTools:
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
                "Body text required for MCP v1."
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
        def run(session: PrincipalSession) -> Any:
            rows = TaskCommentService(session.db).list_comments(
                session.principal, task_id
            )
            return wrap_list(dump_model(rows))

        return run_tool("list_comments", lambda: with_principal("tasks:read", run))

    def add_comment(self, task_id: str, body: str) -> Any:
        def run(session: PrincipalSession) -> Any:
            return dump_model(
                TaskCommentService(session.db).create(
                    session.principal, task_id, TaskCommentIn(body=body)
                )
            )

        return run_tool("add_comment", lambda: with_principal("tasks:comment", run))

    def update_comment(self, task_id: str, comment_id: int, body: str) -> Any:
        def run(session: PrincipalSession) -> Any:
            return dump_model(
                TaskCommentService(session.db).update(
                    session.principal,
                    task_id,
                    comment_id,
                    TaskCommentIn(body=body),
                )
            )

        return run_tool("update_comment", lambda: with_principal("tasks:comment", run))

    def delete_comment(self, task_id: str, comment_id: int) -> Any:
        def run(session: PrincipalSession) -> Any:
            TaskCommentService(session.db).delete(
                session.principal, task_id, comment_id
            )
            return {"ok": True}

        return run_tool("delete_comment", lambda: with_principal("tasks:comment", run))
