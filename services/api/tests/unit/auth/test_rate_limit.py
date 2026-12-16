import pytest

from tests.unit.base import ApiTestCase
from waymark.rate_limit import TokenRateLimiter


def test_token_rate_limiter_sliding_window() -> None:
    limiter = TokenRateLimiter(max_requests=2, window_seconds=10)
    first = limiter.check(7, now=100.0)
    second = limiter.check(7, now=101.0)
    third = limiter.check(7, now=102.0)
    assert first.allowed and first.remaining == 1
    assert second.allowed and second.remaining == 0
    assert not third.allowed
    assert third.retry_after_seconds >= 1
    assert limiter.check(8, now=102.0).allowed
    assert limiter.check(7, now=110.1).allowed


class TestTokenRateLimit(ApiTestCase):
    def test_bearer_token_over_limit_returns_429(
        self, tmp_path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.boot_client(
            tmp_path,
            monkeypatch,
            extra_env={
                "RATE_LIMIT_TOKEN_REQUESTS": "3",
                "RATE_LIMIT_TOKEN_WINDOW_SECONDS": "60",
            },
        )
        owner = self.bootstrap_owner()
        raw, _token_id = self.mint_api_token(user_id=owner["id"], name="rate-agent")
        headers = self.bearer(raw)

        ok_codes = []
        for _ in range(3):
            res = self.http.get("/api/tasks", headers=headers, expect_status=None)
            ok_codes.append(res.status)
            assert res.headers.get("X-RateLimit-Limit") == "3"
        assert ok_codes == [200, 200, 200]

        blocked = self.http.get("/api/tasks", headers=headers, expect_status=429)
        body = blocked.json()
        assert body["detail"] == "Rate limit exceeded for API token"
        assert "retry_after" in body
        assert blocked.headers.get("Retry-After")
        assert blocked.headers.get("X-RateLimit-Remaining") == "0"

        self.http.get("/api/tasks")
        self.http.get("/api/health", headers=headers)

    def test_under_limit_token_still_works(
        self, tmp_path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.boot_client(
            tmp_path,
            monkeypatch,
            extra_env={
                "RATE_LIMIT_TOKEN_REQUESTS": "50",
                "RATE_LIMIT_TOKEN_WINDOW_SECONDS": "60",
            },
        )
        owner = self.bootstrap_owner()
        raw, _ = self.mint_api_token(user_id=owner["id"])
        res = self.http.get("/api/auth/me", headers=self.bearer(raw))
        assert res.json()["email"] == self.default_email
        assert res.headers.get("X-RateLimit-Limit") == "50"