"""Session cookie login for API tests."""

from fastapi.testclient import TestClient

from tests.shared.http import HttpClient


class SessionLogin:
    """POST /api/auth/login and assert success."""

    def login(
        self,
        client: TestClient | HttpClient,
        *,
        email: str,
        password: str,
    ) -> None:
        http = client if isinstance(client, HttpClient) else HttpClient(client)
        http.post("/api/auth/login", json={"email": email, "password": password})
