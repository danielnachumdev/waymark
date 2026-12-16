"""Process-local Alembic-migrated SQLite bytes for migration parity tests."""

import logging
import os
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config

_ENV_KEYS = (
    "DATABASE_URL",
    "ARTIFACT_STORAGE",
    "ARTIFACT_LOCAL_ROOT",
    "TOKEN_PEPPER",
)


class MigratedSqliteTemplate:
    """Upgrade once per worker, then copy bytes (for Alembic/model parity checks)."""

    _payload: bytes | None = None

    def materialize(self, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self._cached_payload())

    def _cached_payload(self) -> bytes:
        if self._payload is None:
            MigratedSqliteTemplate._payload = self._build_payload()
        return self._payload

    def _build_payload(self) -> bytes:
        root = Path(tempfile.mkdtemp(prefix="waymark-alembic-"))
        db_path = root / "template.db"
        previous = {key: os.environ.get(key) for key in _ENV_KEYS}
        try:
            self._bind_and_upgrade(db_path, artifact_root=root / "artifacts")
            self._dispose_engine()
            return db_path.read_bytes()
        finally:
            self._restore_env(previous)

    def _bind_and_upgrade(self, db_path: Path, *, artifact_root: Path) -> None:
        from waymark.config import get_settings
        from waymark.db import database

        logging.getLogger("alembic").setLevel(logging.WARNING)
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
        os.environ["ARTIFACT_STORAGE"] = "local"
        os.environ["ARTIFACT_LOCAL_ROOT"] = str(artifact_root)
        os.environ.setdefault("TOKEN_PEPPER", "template-pepper")
        artifact_root.mkdir(parents=True, exist_ok=True)
        get_settings.cache_clear()
        database.rebind()
        command.upgrade(Config("alembic.ini"), "head")

    def _restore_env(self, previous: dict[str, str | None]) -> None:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _dispose_engine(self) -> None:
        from waymark.db import database

        database.engine.dispose()
