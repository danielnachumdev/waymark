"""Task claim / heartbeat / release tools (required for agent writes)."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark_mcp.http_gateway import HttpGateway
from waymark_mcp.tools.tool_errors import call_or_error


class ClaimTools:
    def __init__(self, http: HttpGateway) -> None:
        self._http = http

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
        return call_or_error(
            lambda: self._http.post(
                f"/api/tasks/{task_id}/claim",
                json={"lease_seconds": lease_seconds},
            )
        )

    def heartbeat_task(self, task_id: str, lease_seconds: int | None = None) -> Any:
        body = {"lease_seconds": lease_seconds} if lease_seconds is not None else None
        return call_or_error(
            lambda: self._http.post(f"/api/tasks/{task_id}/heartbeat", json=body)
        )

    def release_task(self, task_id: str) -> Any:
        return call_or_error(
            lambda: self._http.post(f"/api/tasks/{task_id}/release")
        )
