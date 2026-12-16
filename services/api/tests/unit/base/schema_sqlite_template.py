"""Process-local empty SQLite schema cloned for each API test boot."""

import os
import tempfile
from pathlib import Path

_ENV_KEYS = (
    "DATABASE_URL",
    "ARTIFACT_STORAGE",
    "ARTIFACT_LOCAL_ROOT",
    "TOKEN_PEPPER",
    "VAPID_PUBLIC_KEY",
    "VAPID_PRIVATE_KEY",
)


class SchemaSqliteTemplate:
    """create_all + RBAC seed once per worker, then copy bytes into each test DB."""

    _payload: bytes | None = None

    def materialize(self, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self._cached_payload())

    def _cached_payload(self) -> bytes:
        if self._payload is None:
            SchemaSqliteTemplate._payload = self._build_payload()
        return self._payload

    def _build_payload(self) -> bytes:
        root = Path(tempfile.mkdtemp(prefix="waymark-schema-"))
        db_path = root / "template.db"
        previous = {key: os.environ.get(key) for key in _ENV_KEYS}
        try:
            self._bind_and_create(db_path, artifact_root=root / "artifacts")
            self._seed_rbac()
            self._dispose_engine()
            return db_path.read_bytes()
        finally:
            self._restore_env(previous)

    def _bind_and_create(self, db_path: Path, *, artifact_root: Path) -> None:
        import waymark.models  # noqa: F401
        from waymark.config import get_settings
        from waymark.db import Base, database

        os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
        os.environ["ARTIFACT_STORAGE"] = "local"
        os.environ["ARTIFACT_LOCAL_ROOT"] = str(artifact_root)
        os.environ.setdefault("TOKEN_PEPPER", "template-pepper")
        os.environ["VAPID_PUBLIC_KEY"] = ""
        os.environ["VAPID_PRIVATE_KEY"] = ""
        artifact_root.mkdir(parents=True, exist_ok=True)
        get_settings.cache_clear()
        database.rebind()
        Base.metadata.create_all(bind=database.engine)

    def _seed_rbac(self) -> None:
        from waymark.db import database
        from waymark.seed import rbac_seeder

        db = database.session()
        try:
            rbac_seeder.seed(db)
        finally:
            db.close()

    def _restore_env(self, previous: dict[str, str | None]) -> None:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _dispose_engine(self) -> None:
        from waymark.db import database

        database.engine.dispose()
