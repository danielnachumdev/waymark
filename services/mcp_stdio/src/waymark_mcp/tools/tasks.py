"""Task list / CRUD / status / reorder tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark_mcp.http_gateway import HttpGateway
from waymark_mcp.tools.tool_errors import call_or_error, wrap_list


class TaskTools:
    def __init__(self, http: HttpGateway) -> None:
        self._http = http

    def register(self, server: MCPServer) -> None:
        server.add_tool(
            self.list_tasks,
            name="list_tasks",
            description=(
                "List visible tasks (GET /api/tasks). "
                "Optional filters: archived, parent_task_id, roots_only."
            ),
        )
        server.add_tool(
            self.list_inbox,
            name="list_inbox",
            description=(
                "List claimable inbox tasks for agents (GET /api/tasks/inbox)."
            ),
        )
        server.add_tool(
            self.get_task,
            name="get_task",
            description="Get task detail including events (GET /api/tasks/{task_id}).",
        )
        server.add_tool(
            self.create_task,
            name="create_task",
            description=(
                "Create a task (POST /api/tasks). Requires title; optional description, "
                "priority (1-4), parent_task_id, due_at (ISO), "
                "duration_minutes (optional timed event length), "
                "calendar_include, calendar_all_day, external_id."
            ),
        )
        server.add_tool(
            self.update_task,
            name="update_task",
            description=(
                "Patch a task (PATCH /api/tasks/{task_id}). Agent tokens need an active "
                "claim/lease or the API returns 409."
            ),
        )
        server.add_tool(
            self.set_task_status,
            name="set_task_status",
            description=(
                "Set task status (POST /api/tasks/{task_id}/status). "
                "Statuses include backlog, in_progress, on_hold, blocked, failed, "
                "done, cancelled. Agent tokens need an active claim."
            ),
        )
        server.add_tool(
            self.reorder_task,
            name="reorder_task",
            description=(
                "Reorder a task in custom sort (POST /api/tasks/{task_id}/reorder). "
                "Pass before_task_id and/or after_task_id, or neither for end."
            ),
        )

    def list_tasks(
        self,
        archived: bool = False,
        parent_task_id: str | None = None,
        roots_only: bool = False,
    ) -> Any:
        params: dict[str, Any] = {
            "archived": archived,
            "roots_only": roots_only,
        }
        if parent_task_id is not None:
            params["parent_task_id"] = parent_task_id
        return wrap_list(
            call_or_error(lambda: self._http.get("/api/tasks", params=params))
        )

    def list_inbox(self) -> Any:
        return wrap_list(call_or_error(lambda: self._http.get("/api/tasks/inbox")))

    def get_task(self, task_id: str) -> Any:
        return call_or_error(lambda: self._http.get(f"/api/tasks/{task_id}"))

    def create_task(
        self,
        title: str,
        description: str | None = None,
        priority: int = 3,
        parent_task_id: str | None = None,
        due_at: str | None = None,
        duration_minutes: int | None = None,
        calendar_include: bool | None = None,
        calendar_all_day: bool | None = None,
        external_id: str | None = None,
    ) -> Any:
        body: dict[str, Any] = {"title": title, "priority": priority}
        if description is not None:
            body["description"] = description
        if parent_task_id is not None:
            body["parent_task_id"] = parent_task_id
        if due_at is not None:
            body["due_at"] = due_at
        if duration_minutes is not None:
            body["duration_minutes"] = duration_minutes
        if calendar_include is not None:
            body["calendar_include"] = calendar_include
        if calendar_all_day is not None:
            body["calendar_all_day"] = calendar_all_day
        if external_id is not None:
            body["external_id"] = external_id
        return call_or_error(lambda: self._http.post("/api/tasks", json=body))

    def update_task(
        self,
        task_id: str,
        title: str | None = None,
        description: str | None = None,
        priority: int | None = None,
        due_at: str | None = None,
        clear_due_at: bool = False,
        duration_minutes: int | None = None,
        clear_duration_minutes: bool = False,
        calendar_include: bool | None = None,
        calendar_all_day: bool | None = None,
        parent_task_id: str | None = None,
        clear_parent: bool = False,
    ) -> Any:
        body: dict[str, Any] = {}
        if title is not None:
            body["title"] = title
        if description is not None:
            body["description"] = description
        if priority is not None:
            body["priority"] = priority
        if due_at is not None:
            body["due_at"] = due_at
        if clear_due_at:
            body["clear_due_at"] = True
        if duration_minutes is not None:
            body["duration_minutes"] = duration_minutes
        if clear_duration_minutes:
            body["clear_duration_minutes"] = True
        if calendar_include is not None:
            body["calendar_include"] = calendar_include
        if calendar_all_day is not None:
            body["calendar_all_day"] = calendar_all_day
        if parent_task_id is not None:
            body["parent_task_id"] = parent_task_id
        if clear_parent:
            body["clear_parent"] = True
        return call_or_error(
            lambda: self._http.patch(f"/api/tasks/{task_id}", json=body)
        )

    def set_task_status(
        self,
        task_id: str,
        status: str,
        reason: str | None = None,
        last_error: str | None = None,
        outcome: dict[str, Any] | None = None,
    ) -> Any:
        body: dict[str, Any] = {"status": status}
        if reason is not None:
            body["reason"] = reason
        if last_error is not None:
            body["last_error"] = last_error
        if outcome is not None:
            body["outcome"] = outcome
        return call_or_error(
            lambda: self._http.post(f"/api/tasks/{task_id}/status", json=body)
        )

    def reorder_task(
        self,
        task_id: str,
        before_task_id: str | None = None,
        after_task_id: str | None = None,
    ) -> Any:
        body: dict[str, Any] = {}
        if before_task_id is not None:
            body["before_task_id"] = before_task_id
        if after_task_id is not None:
            body["after_task_id"] = after_task_id
        return call_or_error(
            lambda: self._http.post(f"/api/tasks/{task_id}/reorder", json=body)
        )
