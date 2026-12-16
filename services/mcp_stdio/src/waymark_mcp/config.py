"""Env-based settings for the Waymark MCP process."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    api_url: str
    api_token: str

    @classmethod
    def from_env(cls) -> "Settings":
        api_url = os.environ.get("WAYMARK_API_URL", "").strip().rstrip("/")
        api_token = os.environ.get("WAYMARK_API_TOKEN", "").strip()
        if not api_url:
            raise SystemExit("WAYMARK_API_URL is required (e.g. http://127.0.0.1:8000)")
        if not api_token:
            raise SystemExit("WAYMARK_API_TOKEN is required (mint from Account → API tokens)")
        return cls(api_url=api_url, api_token=api_token)
