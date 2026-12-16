"""Process-local password hash cache for fast test user seeding."""

from typing import ClassVar

from waymark.security import password_hasher


class PasswordHashCache:
    """Hash each distinct password once per worker (Argon2 still dominates otherwise)."""

    _hashes: ClassVar[dict[str, str]] = {}

    def hash(self, password: str) -> str:
        cached = self._hashes.get(password)
        if cached is not None:
            return cached
        digest = password_hasher.hash(password)
        self._hashes[password] = digest
        return digest
