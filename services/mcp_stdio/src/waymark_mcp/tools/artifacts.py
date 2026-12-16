"""Task artifact tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from waymark_mcp.http_gateway import HttpGateway
from waymark_mcp.tools.tool_errors import call_or_error, wrap_list


class ArtifactTools:
    def __init__(self, http: HttpGateway) -> None:
        self._http = http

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
        return wrap_list(
            call_or_error(
                lambda: self._http.get(f"/api/tasks/{task_id}/artifacts")
            )
        )

    def create_artifact(
        self,
        task_id: str,
        kind: str,
        title: str,
        content_text: str | None = None,
        content_base64: str | None = None,
        content_type: str | None = None,
    ) -> Any:
        body: dict[str, Any] = {"kind": kind, "title": title}
        if content_text is not None:
            body["content_text"] = content_text
        if content_base64 is not None:
            body["content_base64"] = content_base64
        if content_type is not None:
            body["content_type"] = content_type
        return call_or_error(
            lambda: self._http.post(f"/api/tasks/{task_id}/artifacts", json=body)
        )

    def get_artifact(self, task_id: str, artifact_id: int) -> Any:
        return call_or_error(
            lambda: self._http.get(
                f"/api/tasks/{task_id}/artifacts/{artifact_id}"
            )
        )

    def get_artifact_content(self, task_id: str, artifact_id: int) -> Any:
        return call_or_error(
            lambda: self._http.get(
                f"/api/tasks/{task_id}/artifacts/{artifact_id}/content"
            )
        )
