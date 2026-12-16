from tests.unit.base import ApiTestCase
from waymark.schemas.preferences import ALLOWED_THEME_TOKEN_KEYS, SHADOW_THEME_TOKEN_KEYS


def _full_tokens(*, accent: str = "#4f46e5") -> dict[str, str]:
    tokens: dict[str, str] = {}
    for key in ALLOWED_THEME_TOKEN_KEYS:
        if key in SHADOW_THEME_TOKEN_KEYS:
            tokens[key] = "0 1px 2px rgb(0 0 0 / 0.2)"
        elif key == "accent":
            tokens[key] = accent
        else:
            tokens[key] = "#112233"
    return tokens


_EMPTY_PREFS = {
    "theme": None,
    "locale": None,
    "text_bidi": None,
    "custom_themes": None,
    "task_sort_mode": None,
    "notification_kinds": None,
    "push_notification_kinds": None,
    "notification_sort": None,
    "date_format": None,
    "time_format": None,
}


class TestPreferences(ApiTestCase):
    def test_preferences_require_auth(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.get("/api/me/preferences", expect_status=401)
        self.http.patch(
            "/api/me/preferences", json={"theme": "dark"}, expect_status=401
        )

    def test_preferences_default_empty_and_patch_persists(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        assert self.http.get("/api/me/preferences").json() == _EMPTY_PREFS

        patched = self.http.patch(
            "/api/me/preferences",
            json={
                "theme": "dark",
                "locale": "he",
                "text_bidi": "smart",
                "task_sort_mode": "date",
                "notification_kinds": ["mentioned", "shared"],
                "notification_sort": "oldest",
                "date_format": "DD/MM/YYYY",
                "time_format": "24h",
            },
        ).json()
        expected = {
            **_EMPTY_PREFS,
            "theme": "dark",
            "locale": "he",
            "text_bidi": "smart",
            "task_sort_mode": "date",
            "notification_kinds": ["mentioned", "shared"],
            "notification_sort": "oldest",
            "date_format": "DD/MM/YYYY",
            "time_format": "24h",
        }
        assert patched == expected
        assert self.http.get("/api/me/preferences").json() == expected

        merge = self.http.patch("/api/me/preferences", json={"theme": "light"}).json()
        assert merge == {**expected, "theme": "light"}

    def test_preferences_custom_themes_persist_and_select(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        custom = {
            "id": "c_abcdef12abcdef",
            "name": "Teal desk",
            "base": "dark",
            "tokens": _full_tokens(accent="#14b8a6"),
        }
        body = self.http.patch(
            "/api/me/preferences",
            json={"theme": custom["id"], "custom_themes": [custom]},
        ).json()
        assert body["theme"] == custom["id"]
        assert len(body["custom_themes"]) == 1
        assert body["custom_themes"][0]["name"] == "Teal desk"
        assert body["custom_themes"][0]["tokens"]["accent"] == "#14b8a6"

        renamed = {
            **custom,
            "name": "Ocean night",
            "tokens": _full_tokens(accent="#0ea5e9"),
        }
        again = self.http.patch(
            "/api/me/preferences",
            json={"custom_themes": [renamed]},
        ).json()
        assert again["custom_themes"][0]["name"] == "Ocean night"
        assert again["theme"] == custom["id"]

        cleared = self.http.patch(
            "/api/me/preferences",
            json={"theme": "light", "custom_themes": []},
        ).json()
        assert cleared["custom_themes"] == []
        assert cleared["theme"] == "light"

    def test_preferences_reject_unknown_and_invalid(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        self.http.patch(
            "/api/me/preferences",
            json={"theme": "dark", "favorite_color": "blue"},
            expect_status=422,
        )
        self.http.patch("/api/me/preferences", json={"theme": "neon"}, expect_status=422)
        self.http.patch(
            "/api/me/preferences", json={"locale": "xx"}, expect_status=422
        )
        self.http.patch(
            "/api/me/preferences",
            json={"theme": "c_abcdef12abcdef"},
            expect_status=422,
        )
        self.http.patch(
            "/api/me/preferences",
            json={
                "custom_themes": [
                    {
                        "id": "c_abcdef12abcdef",
                        "name": "Broken",
                        "base": "light",
                        "tokens": {"accent": "#fff"},
                    }
                ]
            },
            expect_status=422,
        )
        self.http.patch(
            "/api/me/preferences",
            json={"task_sort_mode": "priority"},
            expect_status=422,
        )
        self.http.patch(
            "/api/me/preferences",
            json={"notification_kinds": ["heartbeat"]},
            expect_status=422,
        )
        self.http.patch(
            "/api/me/preferences",
            json={"notification_sort": "priority"},
            expect_status=422,
        )
        self.http.patch(
            "/api/me/preferences",
            json={"date_format": "YYYY/MM/DD"},
            expect_status=422,
        )
        self.http.patch(
            "/api/me/preferences", json={"time_format": "military"}, expect_status=422
        )
        self.http.patch(
            "/api/me/preferences", json={"text_bidi": "rtl"}, expect_status=422
        )
        assert self.http.get("/api/me/preferences").json() == _EMPTY_PREFS

    def test_preferences_soft_builtins_and_pastel_alias(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        for theme_id in ("lilac", "sage", "sky", "sand", "dusk", "slate"):
            assert (
                self.http.patch(
                    "/api/me/preferences", json={"theme": theme_id}
                ).json()["theme"]
                == theme_id
            )

        assert (
            self.http.patch(
                "/api/me/preferences", json={"theme": "pastel"}
            ).json()["theme"]
            == "lilac"
        )

    def test_preferences_via_api_token(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, _token_id = self.mint_api_token(user_id=user["id"])

        self.http.patch(
            "/api/me/preferences",
            headers=self.bearer(raw),
            json={"locale": "en"},
        )
        assert self.http.get("/api/me/preferences", headers=self.bearer(raw)).json() == {
            **_EMPTY_PREFS,
            "locale": "en",
        }

    def test_preferences_text_bidi_round_trip(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        assert (
            self.http.patch(
                "/api/me/preferences", json={"text_bidi": "smart"}
            ).json()["text_bidi"]
            == "smart"
        )
        assert (
            self.http.patch(
                "/api/me/preferences", json={"text_bidi": "default"}
            ).json()["text_bidi"]
            == "default"
        )