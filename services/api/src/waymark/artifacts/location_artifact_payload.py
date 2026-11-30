import json
import math
from dataclasses import dataclass

from fastapi import HTTPException, status


@dataclass(frozen=True)
class LocationArtifactPayload:
    """Validated lat/lon payload stored as JSON in artifact content_text."""

    lat: float
    lon: float

    @classmethod
    def parse(cls, content_text: str | None) -> "LocationArtifactPayload":
        raw = (content_text or "").strip()
        if not raw:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "location artifacts require content_text JSON with lat and lon",
            )
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "location artifacts require valid JSON content_text",
            ) from exc
        if not isinstance(data, dict):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "location artifacts require a JSON object content_text",
            )
        return cls(
            lat=cls._require_coord(data, "lat", -90.0, 90.0),
            lon=cls._require_coord(data, "lon", -180.0, 180.0),
        )

    def dump(self) -> str:
        return json.dumps({"lat": self.lat, "lon": self.lon}, separators=(",", ":"))

    @staticmethod
    def _require_coord(data: dict, key: str, lo: float, hi: float) -> float:
        if key not in data:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"location artifacts require numeric {key}",
            )
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"location artifacts require numeric {key}",
            )
        number = float(value)
        if not math.isfinite(number) or number < lo or number > hi:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"location {key} must be between {lo} and {hi}",
            )
        return number
