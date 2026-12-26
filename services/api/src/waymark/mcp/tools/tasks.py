"""Task list / CRUD / status / reorder MCP tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark.api.tasks.task_service import TaskService
from waymark.mcp.principal_session import PrincipalSession, with_principal
from waymark.mcp.tool_errors import dump_model, run_tool, wrap_list
from waymark.schemas import TaskCreate, TaskReorder, TaskStatusIn, TaskUpdate


class TaskTools:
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
        def run(session: PrincipalSession) -> Any:
            rows = TaskService(session.db).list_tasks(
                session.principal,
                archived=archived,
                parent_task_id=parent_task_id,
                roots_only=roots_only,
            )
            return wrap_list(dump_model(rows))

        return run_tool("list_tasks", lambda: with_principal("tasks:read", run))

    def list_inbox(self) -> Any:
        def run(session: PrincipalSession) -> Any:
            rows = TaskService(session.db).list_inbox(
                session.principal,
                priority=None,
                due_before=None,
                limit=50,
            )
            return wrap_list(dump_model(rows))

        return run_tool("list_inbox", lambda: with_principal("tasks:read", run))

    def get_task(self, task_id: str) -> Any:
        def run(session: PrincipalSession) -> Any:
            return dump_model(TaskService(session.db).get_detail(session.principal, task_id))

        return run_tool("get_task", lambda: with_principal("tasks:read", run))

    def create_task(
        self,
        title: str,
        description: str | None = None,
        priority: int = 3,
        parent_task_id: str | None = None,
        due_at: str | None = None,
        duration_minutes: int | None = None,
        calendar_include: bool = True,
        calendar_all_day: bool | None = None,
        external_id: str | None = None,
    ) -> Any:
        def run(session: PrincipalSession) -> Any:
            body = TaskCreate(
                title=title,
                description=description,
                priority=priority,
                parent_task_id=parent_task_id,
                due_at=due_at,
                duration_minutes=duration_minutes,
                calendar_include=calendar_include,
                calendar_all_day=calendar_all_day,
                external_id=external_id,
            )
            task, _created = TaskService(session.db).create(session.principal, body)
            return dump_model(task)

        return run_tool("create_task", lambda: with_principal("tasks:write", run))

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
        def run(session: PrincipalSession) -> Any:
            body = TaskUpdate(
                title=title,
                description=description,
                priority=priority,
                due_at=due_at,
                clear_due_at=clear_due_at,
                duration_minutes=duration_minutes,
                clear_duration_minutes=clear_duration_minutes,
                calendar_include=calendar_include,
                calendar_all_day=calendar_all_day,
                parent_task_id=parent_task_id,
                clear_parent=clear_parent,
            )
            return dump_model(
                TaskService(session.db).update(session.principal, task_id, body)
            )

        return run_tool("update_task", lambda: with_principal("tasks:write", run))

    def set_task_status(self, task_id: str, status: str) -> Any:
        def run(session: PrincipalSession) -> Any:
            body = TaskStatusIn(status=status)
            return dump_model(
                TaskService(session.db).set_status(session.principal, task_id, body)
            )

        return run_tool("set_task_status", lambda: with_principal("tasks:write", run))

    def reorder_task(
        self,
        task_id: str,
        before_task_id: str | None = None,
        after_task_id: str | None = None,
    ) -> Any:
        def run(session: PrincipalSession) -> Any:
            body = TaskReorder(
                before_task_id=before_task_id,
                after_task_id=after_task_id,
            )
            return dump_model(
                TaskService(session.db).reorder(session.principal, task_id, body)
            )

        return run_tool("reorder_task", lambda: with_principal("tasks:write", run))
