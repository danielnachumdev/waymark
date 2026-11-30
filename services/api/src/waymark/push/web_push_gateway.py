import logging
from typing import Any

from pywebpush import WebPushException, webpush

from waymark.push.vapid_key_store import VapidKeyStore, vapid_key_store

logger = logging.getLogger(__name__)


class WebPushGateway:
    """Raw Web Push protocol POSTs via pywebpush."""

    def __init__(self, keys: VapidKeyStore | None = None) -> None:
        self._keys = keys or vapid_key_store

    def post(
        self,
        *,
        endpoint: str,
        p256dh: str,
        auth: str,
        payload: str,
        ttl: int = 86400,
    ) -> int:
        """Send encrypted push. Returns HTTP status. Raises on transport failure."""
        try:
            response = webpush(
                subscription_info={
                    "endpoint": endpoint,
                    "keys": {"p256dh": p256dh, "auth": auth},
                },
                data=payload,
                vapid_private_key=self._keys.private_key(),
                vapid_claims={"sub": self._keys.subject()},
                ttl=ttl,
                timeout=10.0,
            )
        except WebPushException as exc:
            status = self._status_from_exception(exc)
            if status is not None:
                return status
            raise
        if response is None:
            return 201
        if isinstance(response, str):
            return 201
        return int(getattr(response, "status_code", 201))

    @staticmethod
    def _status_from_exception(exc: WebPushException) -> int | None:
        response: Any = getattr(exc, "response", None)
        if response is None:
            return None
        code = getattr(response, "status_code", None)
        return int(code) if code is not None else None
