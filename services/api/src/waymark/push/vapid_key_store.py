import base64
import json
import logging
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from py_vapid import Vapid

from waymark.config import ROOT, get_settings

logger = logging.getLogger(__name__)


class VapidKeyStore:
    """Resolve VAPID keys from settings or a durable local file."""

    def __init__(self, path: Path | None = None) -> None:
        self._path_override = path
        self._cached: tuple[str, str] | None = None

    @property
    def _path(self) -> Path:
        if self._path_override is not None:
            return self._path_override
        return self._default_path()

    def public_key(self) -> str:
        return self._pair()[0]

    def private_key(self) -> str:
        return self._pair()[1]

    def subject(self) -> str:
        return get_settings().vapid_subject.strip() or "mailto:admin@example.com"

    def _pair(self) -> tuple[str, str]:
        if self._cached is not None:
            return self._cached
        settings = get_settings()
        public = settings.vapid_public_key.strip()
        private = settings.vapid_private_key.strip()
        if public and private:
            self._cached = (public, private)
            return self._cached
        if public or private:
            raise RuntimeError(
                "Both VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY must be set together"
            )
        self._cached = self._load_or_create_local()
        return self._cached

    def _load_or_create_local(self) -> tuple[str, str]:
        path = self._path
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            public = str(data.get("public_key", "")).strip()
            private = str(data.get("private_key", "")).strip()
            if public and private:
                return public, private
        public, private = self._generate()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {"public_key": public, "private_key": private},
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        logger.warning(
            "Generated local VAPID keys at %s — set VAPID_PUBLIC_KEY / "
            "VAPID_PRIVATE_KEY for production",
            path,
        )
        return public, private

    @staticmethod
    def _default_path() -> Path:
        url = get_settings().database_url
        if url.startswith("sqlite:///"):
            db_path = Path(url.removeprefix("sqlite:///"))
            return db_path.parent / "vapid.json"
        return ROOT / "data" / "vapid.json"

    @staticmethod
    def _generate() -> tuple[str, str]:
        vapid = Vapid()
        vapid.generate_keys()
        private = vapid.private_key
        assert isinstance(private, ec.EllipticCurvePrivateKey)
        raw_private = private.private_numbers().private_value.to_bytes(32, "big")
        raw_public = private.public_key().public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
        return (
            base64.urlsafe_b64encode(raw_public).rstrip(b"=").decode("ascii"),
            base64.urlsafe_b64encode(raw_private).rstrip(b"=").decode("ascii"),
        )


vapid_key_store = VapidKeyStore()
