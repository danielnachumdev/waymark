import asyncio
from pathlib import Path

from tests.unit.base import ApiTestCase
from waymark.mcp.auth import WaymarkApiTokenVerifier


class TestMcpAuth(ApiTestCase):
    def test_verifier_accepts_minted_token(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        owner = self.boot_owner(tmp_path, monkeypatch)
        raw, token_id = self.mint_api_token(user_id=owner["id"], name="mcp-auth")
        access = asyncio.run(WaymarkApiTokenVerifier().verify_token(raw))
        assert access is not None
        assert access.claims is not None
        assert access.claims["token_id"] == token_id
        assert access.claims["user_id"] == owner["id"]
        assert access.claims["email"] == owner["email"]

    def test_verifier_rejects_unknown_token(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        access = asyncio.run(
            WaymarkApiTokenVerifier().verify_token("dckt_not_a_real_token")
        )
        assert access is None
