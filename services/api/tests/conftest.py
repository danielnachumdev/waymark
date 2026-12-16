"""Root pytest hooks — fast auth hashing, markers, engine cleanup."""

from __future__ import annotations

import pytest
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "unit: fast mocked unit tests")
    config.addinivalue_line("markers", "integration: API / DB integration tests")


@pytest.fixture(autouse=True)
def _fast_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use a minimal Argon2 cost so register/login dominate less of wall time."""
    from waymark.security.password_hasher import password_hasher

    monkeypatch.setattr(
        password_hasher,
        "_hasher",
        PasswordHash((Argon2Hasher(time_cost=1, memory_cost=8, parallelism=1),)),
    )


@pytest.fixture(autouse=True)
def _dispose_db_engine() -> None:
    """Drop SQLite connections after each test (avoids ResourceWarning leaks)."""
    yield
    import gc

    from waymark.config import get_settings
    from waymark.db import database
    from waymark.push.vapid_key_store import vapid_key_store

    if getattr(database, "engine", None) is not None:
        database.engine.dispose()
    vapid_key_store._cached = None
    get_settings.cache_clear()
    gc.collect()
