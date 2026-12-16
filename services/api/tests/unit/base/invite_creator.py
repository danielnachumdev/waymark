"""Registration invite creation for tests (users:admin)."""

from fastapi.testclient import TestClient

from tests.shared.http import HttpClient


class InviteCreator:
    """POST /api/invites as the signed-in owner/admin."""

    def create(
        self,
        client: TestClient | HttpClient,
        *,
        email: str | None = None,
        with_collaborator_request: bool = False,
    ) -> dict:
        http = client if isinstance(client, HttpClient) else HttpClient(client)
        payload: dict = {"with_collaborator_request": with_collaborator_request}
        if email is not None:
            payload["email"] = email
        return http.post("/api/invites", json=payload, expect_status=201).json()
