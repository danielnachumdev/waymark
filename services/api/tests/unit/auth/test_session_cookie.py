from tests.unit.base import ApiTestCase


def _set_cookie_header(response) -> str:
    raw = response.headers.get_list("set-cookie")
    for item in raw:
        if item.startswith("waymark_session="):
            return item
    raise AssertionError(f"no waymark_session Set-Cookie in {raw!r}")


class TestSessionCookie(ApiTestCase):
    def test_session_cookie_defaults_httponly_lax_not_secure(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        res = self.http.post(
            "/api/auth/bootstrap",
            json={
                "email": self.default_email,
                "display_name": self.default_display_name,
                "password": self.default_password,
            },
        )
        header = _set_cookie_header(res.raw).lower()
        assert "httponly" in header
        assert "samesite=lax" in header
        assert "secure" not in header

    def test_session_cookie_secure_when_configured(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(
            tmp_path, monkeypatch, extra_env={"SESSION_COOKIE_SECURE": "true"}
        )
        res = self.http.post(
            "/api/auth/bootstrap",
            json={
                "email": self.default_email,
                "display_name": self.default_display_name,
                "password": self.default_password,
            },
        )
        header = _set_cookie_header(res.raw).lower()
        assert "httponly" in header
        assert "samesite=lax" in header
        assert "secure" in header