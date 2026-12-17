"""Served deploy build id (CD ``WAYMARK_BUILD_ID``) for stale-bundle checks."""

from __future__ import annotations

import re
from pathlib import Path

_SAFE_ID = re.compile(r"^[0-9A-Za-z._-]{1,64}$")
_DEFAULT_FILE = Path("/app/WAYMARK_BUILD_ID")


def normalize_build_id(raw: str | None) -> str | None:
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    if value and _SAFE_ID.match(value):
        return value
    return None


def read_build_id_file(path: Path = _DEFAULT_FILE) -> str | None:
    try:
        return normalize_build_id(path.read_text(encoding="utf-8"))
    except OSError:
        return None


def resolve_build_id(
    *,
    env_value: str | None = None,
    file_path: Path = _DEFAULT_FILE,
) -> str | None:
    """Prefer env (Compose/CD), then the file stamped into the API image."""
    from_env = normalize_build_id(env_value)
    if from_env:
        return from_env
    return read_build_id_file(file_path)
