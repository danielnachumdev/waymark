import time
from datetime import UTC, datetime, timedelta

from tests.unit.base import ApiTestCase


class TestCalendarFeed(ApiTestCase):
    def _create_feed(
        self,
        *,
        name: str = "calendar",
        redacted: bool = False,
        expires_at: str | None = None,
    ) -> dict:
        body: dict = {"name": name, "redacted": redacted}
        if expires_at is not None:
            body["expires_at"] = expires_at
        return self.http.post(
            "/api/me/calendar-feeds", json=body, expect_status=201
        ).json()

    def test_multi_feeds_full_redacted_rename_revoke_and_public_ics(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        assert self.http.get("/api/me/calendar-feeds").json() == []

        due = (datetime.now(UTC) + timedelta(days=2)).isoformat()
        owned_id = self.http.post(
            "/api/tasks",
            json={
                "title": "Owner due",
                "priority": 2,
                "due_at": due,
                "description": "Secret note with person@example.com",
            },
            expect_status=201,
        ).json()["id"]
        self.http.post(
            "/api/tasks", json={"title": "No due", "priority": 2}, expect_status=201
        )
        done = self.http.post(
            "/api/tasks",
            json={"title": "Done due", "priority": 2, "due_at": due},
            expect_status=201,
        ).json()
        self.http.post(f"/api/tasks/{done['id']}/status", json={"status": "done"})

        full = self._create_feed(name="work")
        redacted = self._create_feed(name="busy", redacted=True)
        assert full["token"].startswith("wcf_")
        assert redacted["token"].startswith("wcf_")
        assert full["redacted"] is False
        assert redacted["redacted"] is True
        assert full["expires_at"] is None
        assert "token" not in self.http.get("/api/me/calendar-feeds").json()[0]

        feeds = self.http.get("/api/me/calendar-feeds").json()
        assert len(feeds) == 2
        assert {f["name"] for f in feeds} == {"work", "busy"}

        renamed = self.http.patch(
            f"/api/me/calendar-feeds/{full['id']}",
            json={"name": "office"},
        ).json()
        assert renamed["name"] == "office"
        assert renamed["redacted"] is False

        guest = self.http_for(self.fresh_client())
        ics = guest.get(f"/api/public/calendar/{full['token']}.ics")
        assert "text/calendar" in ics.headers["content-type"]
        body = ics.body
        assert "BEGIN:VCALENDAR" in body
        assert "REFRESH-INTERVAL;VALUE=DURATION:PT30M" in body
        assert "X-PUBLISHED-TTL:PT30M" in body
        assert "SUMMARY:Owner due" in body
        assert f"UID:{owned_id}@waymark" in body
        assert f"/tasks/{owned_id}" in body
        assert "Secret note with person@example.com" in body
        assert "SUMMARY:No due" not in body
        assert "SUMMARY:Done due" not in body

        red_body = guest.get(f"/api/public/calendar/{redacted['token']}.ics").body
        assert "SUMMARY:Waymark task" in red_body
        assert "SUMMARY:Owner due" not in red_body
        assert "person@example.com" not in red_body
        assert f"/tasks/{owned_id}" not in red_body

        guest.get(f"/api/public/calendar/{full['token']}/redacted.ics", expect_status=404)

        revoked = self.http.post(f"/api/me/calendar-feeds/{full['id']}/revoke").json()
        assert revoked["revoked_at"] is not None
        remaining = self.http.get("/api/me/calendar-feeds").json()
        assert len(remaining) == 1
        assert remaining[0]["name"] == "busy"
        guest.get(f"/api/public/calendar/{full['token']}.ics", expect_status=404)
        guest.get(f"/api/public/calendar/{redacted['token']}.ics")
        guest.get("/api/public/calendar/wcf_not-real.ics", expect_status=404)

    def test_expired_feed_returns_404(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
        feed = self._create_feed(name="old", expires_at=past)
        guest = self.http_for(self.fresh_client())
        guest.get(f"/api/public/calendar/{feed['token']}.ics", expect_status=404)

    def test_shared_task_prefixed_in_sharee_feed(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        due = (datetime.now(UTC) + timedelta(days=3)).isoformat()
        shared_id = self.http.post(
            "/api/tasks",
            json={"title": "Team deadline", "priority": 2, "due_at": due},
            expect_status=201,
        ).json()["id"]
        self.seed_collaborator(email="alex@example.com", display_name="Alex")
        self.http.post(
            f"/api/tasks/{shared_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password=self.member_password)
        self.http.post(
            "/api/tasks",
            json={"title": "Alex own", "priority": 2, "due_at": due},
            expect_status=201,
        )
        full = self._create_feed(name="calendar")
        redacted = self._create_feed(name="busy", redacted=True)

        guest = self.http_for(self.fresh_client())
        body = guest.get(f"/api/public/calendar/{full['token']}.ics").body
        assert "SUMMARY:Alex own" in body
        assert "SUMMARY:[Shared] Team deadline" in body
        red = guest.get(f"/api/public/calendar/{redacted['token']}.ics").body
        assert "SUMMARY:Alex own" not in red
        assert "Team deadline" not in red
        assert "SUMMARY:Waymark task" in red
        assert "SUMMARY:[Shared] Waymark task" in red

    def test_exact_due_is_timed_and_horizon_due_stays_all_day(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        self.http.post(
            "/api/tasks",
            json={
                "title": "Standup prep",
                "priority": 2,
                "due_at": "2026-12-24T14:00:00Z",
                "due_horizon": "exact",
            },
            expect_status=201,
        )
        self.http.post(
            "/api/tasks",
            json={
                "title": "Week wrap",
                "priority": 2,
                "due_at": "2026-12-26T21:59:59.999Z",
                "due_horizon": "week",
            },
            expect_status=201,
        )
        feed = self._create_feed(name="calendar")
        guest = self.http_for(self.fresh_client())
        body = guest.get(f"/api/public/calendar/{feed['token']}.ics").body
        timed = _vevent(body, "Standup prep")
        all_day = _vevent(body, "Week wrap")
        assert "DTSTART:20261224T140000Z" in timed
        assert "DTEND:20261224T143000Z" in timed
        assert "VALUE=DATE" not in timed
        assert "DTSTART;VALUE=DATE:20261226" in all_day
        assert "DTEND:" not in all_day

    def test_event_revision_advances_when_the_due_changes(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        created = self.http.post(
            "/api/tasks",
            json={
                "title": "Standup prep",
                "priority": 2,
                "due_at": "2026-12-24T14:00:00Z",
                "due_horizon": "exact",
            },
            expect_status=201,
        ).json()
        feed = self._create_feed(name="calendar")
        guest = self.http_for(self.fresh_client())
        first = _vevent(
            guest.get(f"/api/public/calendar/{feed['token']}.ics").body,
            "Standup prep",
        )
        assert "LAST-MODIFIED:" in first
        first_sequence = _sequence(first)
        assert first_sequence > 0

        unchanged = _vevent(
            guest.get(f"/api/public/calendar/{feed['token']}.ics").body,
            "Standup prep",
        )
        assert _sequence(unchanged) == first_sequence

        time.sleep(1.1)
        self.http.patch(
            f"/api/tasks/{created['id']}",
            json={
                "due_at": "2026-12-24T16:00:00Z",
                "due_horizon": "exact",
            },
        )
        updated = _vevent(
            guest.get(f"/api/public/calendar/{feed['token']}.ics").body,
            "Standup prep",
        )
        assert "DTSTART:20261224T160000Z" in updated
        assert _sequence(updated) > first_sequence
        assert _last_modified(updated) >= _last_modified(first)

    def test_timed_duration_controls_ics_span_and_clear_restores_default(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        unset = self.http.post(
            "/api/tasks",
            json={
                "title": "Default block",
                "priority": 2,
                "due_at": "2026-12-24T14:00:00Z",
                "due_horizon": "exact",
            },
            expect_status=201,
        ).json()
        timed = self.http.post(
            "/api/tasks",
            json={
                "title": "Long review",
                "priority": 2,
                "due_at": "2026-12-24T14:00:00Z",
                "due_horizon": "exact",
                "duration_minutes": 90,
            },
            expect_status=201,
        ).json()
        horizon = self.http.post(
            "/api/tasks",
            json={
                "title": "Week wrap",
                "priority": 2,
                "due_at": "2026-12-26T21:59:59.999Z",
                "due_horizon": "week",
                "duration_minutes": 90,
            },
            expect_status=201,
        ).json()
        feed = self._create_feed(name="calendar")
        guest = self.http_for(self.fresh_client())
        body = guest.get(f"/api/public/calendar/{feed['token']}.ics").body
        default_event = _vevent(body, "Default block")
        long_event = _vevent(body, "Long review")
        all_day = _vevent(body, "Week wrap")
        assert "DTSTART:20261224T140000Z" in default_event
        assert "DTEND:20261224T143000Z" in default_event
        assert "DTSTART:20261224T140000Z" in long_event
        assert "DTEND:20261224T153000Z" in long_event
        assert "DTSTART;VALUE=DATE:20261226" in all_day
        assert "DTEND:" not in all_day
        assert unset["duration_minutes"] is None
        assert timed["duration_minutes"] == 90
        assert horizon["duration_minutes"] == 90
        assert unset["calendar_include"] is True
        assert unset["calendar_all_day"] is False
        assert horizon["calendar_all_day"] is True

        time.sleep(1.1)
        first_sequence = _sequence(long_event)
        self.http.patch(
            f"/api/tasks/{timed['id']}",
            json={"duration_minutes": 45},
        )
        changed = _vevent(
            guest.get(f"/api/public/calendar/{feed['token']}.ics").body,
            "Long review",
        )
        assert "DTEND:20261224T144500Z" in changed
        assert _sequence(changed) > first_sequence
        assert _last_modified(changed) >= _last_modified(long_event)

        time.sleep(1.1)
        changed_sequence = _sequence(changed)
        self.http.patch(
            f"/api/tasks/{timed['id']}",
            json={"clear_duration_minutes": True},
        )
        restored = _vevent(
            guest.get(f"/api/public/calendar/{feed['token']}.ics").body,
            "Long review",
        )
        assert "DTEND:20261224T143000Z" in restored
        assert _sequence(restored) > changed_sequence
        assert _last_modified(restored) >= _last_modified(changed)

    def test_calendar_settings_control_include_and_all_day(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        timed = self.http.post(
            "/api/tasks",
            json={
                "title": "Timed standup",
                "priority": 2,
                "due_at": "2026-12-24T14:00:00Z",
                "due_horizon": "exact",
            },
            expect_status=201,
        ).json()
        horizon = self.http.post(
            "/api/tasks",
            json={
                "title": "Week wrap",
                "priority": 2,
                "due_at": "2026-12-26T21:59:59.999Z",
                "due_horizon": "week",
                "duration_minutes": 90,
            },
            expect_status=201,
        ).json()
        feed = self._create_feed(name="calendar")
        guest = self.http_for(self.fresh_client())

        self.http.patch(
            f"/api/tasks/{timed['id']}",
            json={"calendar_all_day": True},
        )
        all_day = _vevent(
            guest.get(f"/api/public/calendar/{feed['token']}.ics").body,
            "Timed standup",
        )
        assert "DTSTART;VALUE=DATE:20261224" in all_day
        assert "DTEND:" not in all_day

        self.http.patch(
            f"/api/tasks/{horizon['id']}",
            json={"calendar_all_day": False},
        )
        timed_horizon = _vevent(
            guest.get(f"/api/public/calendar/{feed['token']}.ics").body,
            "Week wrap",
        )
        assert "DTSTART:20261226T215959Z" in timed_horizon
        assert "DTEND:20261226T232959Z" in timed_horizon

        self.http.patch(
            f"/api/tasks/{timed['id']}",
            json={"calendar_include": False},
        )
        body = guest.get(f"/api/public/calendar/{feed['token']}.ics").body
        assert "SUMMARY:Timed standup" not in body
        assert "SUMMARY:Week wrap" in body

        hidden = self.http.post(
            "/api/tasks",
            json={
                "title": "Hidden review",
                "priority": 2,
                "due_at": "2026-12-24T16:00:00Z",
                "calendar_include": False,
            },
            expect_status=201,
        ).json()
        assert hidden["calendar_include"] is False
        assert hidden["calendar_all_day"] is False
        body = guest.get(f"/api/public/calendar/{feed['token']}.ics").body
        assert "SUMMARY:Hidden review" not in body


def _vevent(ics: str, summary: str) -> str:
    marker = f"SUMMARY:{summary}"
    start = ics.rfind("BEGIN:VEVENT", 0, ics.index(marker))
    end = ics.index("END:VEVENT", start)
    return ics[start:end]


def _sequence(vevent: str) -> int:
    for line in vevent.splitlines():
        if line.startswith("SEQUENCE:"):
            return int(line.split(":", 1)[1])
    raise AssertionError("SEQUENCE missing")


def _last_modified(vevent: str) -> str:
    for line in vevent.splitlines():
        if line.startswith("LAST-MODIFIED:"):
            return line.split(":", 1)[1]
    raise AssertionError("LAST-MODIFIED missing")
