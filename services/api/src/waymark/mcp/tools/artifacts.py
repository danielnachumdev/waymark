"""Task artifact MCP tools."""

import base64
from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark.api.tasks.task_response_mapper import TaskResponseMapper
from waymark.artifacts.artifact_service import ArtifactService
from waymark.mcp.principal_session import PrincipalSession, with_principal
from waymark.mcp.tool_errors import dump_model, run_tool, wrap_list
from waymark.schemas import ArtifactCreate


class ArtifactTools:
    def register(self, server: MCPServer) -> None:
        server.add_tool(
            self.list_artifacts,
            name="list_artifacts",
            description="List artifacts on a task (GET /api/tasks/{task_id}/artifacts).",
        )
        server.add_tool(
            self.create_artifact,
            name="create_artifact",
            description=(
                "Create an artifact (POST /api/tasks/{task_id}/artifacts). "
                "kind: link|text|file|json|location. For text use content_text; "
                "for file use content_base64 (+ optional content_type); "
                "for link put URL in content_text. Agent tokens need an active claim."
            ),
        )
        server.add_tool(
            self.get_artifact,
            name="get_artifact",
            description=(
                "Get artifact metadata (GET /api/tasks/{task_id}/artifacts/{artifact_id})."
            ),
        )
        server.add_tool(
            self.get_artifact_content,
            name="get_artifact_content",
            description=(
                "Download artifact bytes "
                "(GET /api/tasks/{task_id}/artifacts/{artifact_id}/content). "
                "Non-JSON responses return body_base64."
            ),
        )

    def list_artifacts(self, task_id: str) -> Any:
        def run(session: PrincipalSession) -> Any:
            service = ArtifactService(session.db)
            mapper = TaskResponseMapper(session.db)
            rows = service.list_artifacts(session.principal, task_id)
            return wrap_list(
                [
                    dump_model(
                        mapper.artifact_out(
                            artifact,
                            can_modify=service.can_modify(
                                session.principal, artifact
                            ),
                        )
                    )
                    for artifact in rows
                ]
            )

        return run_tool("list_artifacts", lambda: with_principal("tasks:read", run))

    def create_artifact(
        self,
        task_id: str,
        kind: str,
        title: str,
        content_text: str | None = None,
        content_base64: str | None = None,
        content_type: str | None = None,
    ) -> Any:
        def run(session: PrincipalSession) -> Any:
            body = ArtifactCreate(
                kind=kind,
                title=title,
                content_text=content_text,
                content_base64=content_base64,
                content_type=content_type,
            )
            service = ArtifactService(session.db)
            artifact = service.create(session.principal, task_id, body)
            mapper = TaskResponseMapper(session.db)
            return dump_model(
                mapper.artifact_out(artifact, can_modify=True)
            )

        return run_tool(
            "create_artifact", lambda: with_principal("artifacts:write", run)
        )

    def get_artifact(self, task_id: str, artifact_id: int) -> Any:
        def run(session: PrincipalSession) -> Any:
            service = ArtifactService(session.db)
            artifact = service.get_artifact(
                session.principal, task_id, artifact_id
            )
            mapper = TaskResponseMapper(session.db)
            return dump_model(
                mapper.artifact_out(
                    artifact,
                    can_modify=service.can_modify(session.principal, artifact),
                )
            )

        return run_tool("get_artifact", lambda: with_principal("tasks:read", run))

    def get_artifact_content(self, task_id: str, artifact_id: int) -> Any:
        def run(session: PrincipalSession) -> Any:
            content = ArtifactService(session.db).get_content(
                session.principal, task_id, artifact_id
            )
            return {
                "content_type": content.response_media_type,
                "filename": content.filename,
                "body_base64": base64.b64encode(content.data).decode("ascii"),
            }

        return run_tool(
            "get_artifact_content", lambda: with_principal("tasks:read", run)
        )

