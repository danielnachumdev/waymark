"""Task claim / heartbeat / release MCP tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark.api.tasks.task_service import TaskService
from waymark.mcp.principal_session import PrincipalSession, with_principal
from waymark.mcp.tool_errors import dump_model, run_tool
from waymark.schemas import TaskClaimIn


class ClaimTools:
    def register(self, server: MCPServer) -> None:
        server.add_tool(
            self.claim_task,
            name="claim_task",
            description=(
                "Claim a task lease (POST /api/tasks/{task_id}/claim). "
                "Required before agent writes. Optional lease_seconds (default 900)."
            ),
        )
        server.add_tool(
            self.heartbeat_task,
            name="heartbeat_task",
            description=(
                "Renew the active claim lease (POST /api/tasks/{task_id}/heartbeat)."
            ),
        )
        server.add_tool(
            self.release_task,
            name="release_task",
            description="Release the claim (POST /api/tasks/{task_id}/release).",
        )

    def claim_task(self, task_id: str, lease_seconds: int = 900) -> Any:
        def run(session: PrincipalSession) -> Any:
            body = TaskClaimIn(lease_seconds=lease_seconds)
            return dump_model(
                TaskService(session.db).claim(session.principal, task_id, body)
            )

        return run_tool("claim_task", lambda: with_principal("tasks:claim", run))

    def heartbeat_task(
        self, task_id: str, lease_seconds: int | None = None
    ) -> Any:
        def run(session: PrincipalSession) -> Any:
            body = (
                TaskClaimIn(lease_seconds=lease_seconds)
                if lease_seconds is not None
                else None
            )
            return dump_model(
                TaskService(session.db).heartbeat(session.principal, task_id, body)
            )

        return run_tool("heartbeat_task", lambda: with_principal("tasks:claim", run))

    def release_task(self, task_id: str) -> Any:
        def run(session: PrincipalSession) -> Any:
            return dump_model(
                TaskService(session.db).release(session.principal, task_id)
            )

        return run_tool("release_task", lambda: with_principal("tasks:claim", run))
