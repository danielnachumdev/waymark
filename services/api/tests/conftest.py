from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "test.db"
    artifact_root = tmp_path / "artifacts"
    vapid_path = tmp_path / "vapid.json"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("ARTIFACT_STORAGE", "local")
    monkeypatch.setenv("ARTIFACT_LOCAL_ROOT", str(artifact_root))
    monkeypatch.setenv("VAPID_PUBLIC_KEY", "")
    monkeypatch.setenv("VAPID_PRIVATE_KEY", "")
    from waymark.config import get_settings
    from waymark.db import Base, database
    import waymark.models  # noqa: F401
    from waymark.push.vapid_key_store import vapid_key_store
    from waymark.seed import rbac_seeder

    get_settings.cache_clear()
    vapid_key_store._path_override = vapid_path
    vapid_key_store._cached = None
    database.rebind()
    Base.metadata.create_all(bind=database.engine)
    session = database.session()
    try:
        rbac_seeder.seed(session)
    finally:
        session.close()
    yield
    vapid_key_store._cached = None
    get_settings.cache_clear()
