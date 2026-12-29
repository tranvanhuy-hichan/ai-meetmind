from __future__ import annotations

import os
import re
import socket
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-insecure-secret-change-me-in-production"

DEFAULT_CONFIG: dict[str, Any] = {
    "bot": {"adapter": "fake", "speed": 1.0},
    "asr": {"adapter": "none"},
    "translator": {"adapter": "demo"},
    "llm": {"adapter": "demo"},
    "minutes": {"auto": True, "output_lang": "Vietnamese"},
    "storage": {"adapter": "local"},
    "email": {"adapter": "console"},
}


class Settings(BaseSettings):
    """Deployment settings (secrets, paths). Which adapters run is chosen in config.yaml."""

    model_config = SettingsConfigDict(env_prefix="MEETMIND_", env_file=(".env", "config/env/api.env"), extra="ignore")

    config_path: Path = Path("config/api/local.yaml")
    database_url: str = "sqlite+aiosqlite:///./.local/api/meetmind.db"
    data_dir: Path = Path(".local/api")
    prompts_dir: Path = Path(__file__).resolve().parents[1] / "prompts"
    jwt_secret: str = DEV_SECRET
    jwt_ttl_hours: int = 24 * 7
    cors_origins: list[str] = ["http://localhost:3000"]
    app_url: str = "http://localhost:3000"  # base of the links in emails
    max_upload_mb: int = 50
    # "Sign in with Google": the OAuth client id (public, not a secret). Empty = Google sign-in off.
    google_client_id: str = ""
    google_allowed_domains: list[str] = []  # e.g. ["congty.com"]; empty = any Google account
    # Creating Meet rooms from MeetMind needs the client secret as well, and the address the browser uses to reach
    # this API: Google sends the user back to <public_api_url>/api/google/callback (register it in the Google console).
    google_client_secret: str = ""
    zoom_client_id: str = ""  # a Zoom General app; Zoom sends the user back to <public_api_url>/api/zoom/callback
    zoom_client_secret: str = ""
    zoom_redirect_uri: str = ""  # Zoom refuses "localhost", so locally this is http://127.0.0.1:8000/api/zoom/callback
    # LiveKit: MeetMind's own video rooms. All three are needed; empty = LiveKit cannot be chosen.
    livekit_url: str = ""  # wss://<project>.livekit.cloud
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    # State shared by several API processes. Empty = kept in this process, so only one may run.
    redis_url: str = ""
    node_id: str = socket.gethostname()  # must differ between API processes
    # Set on a worker machine only: "IP:port" where the gateway of the main machine reaches this process.
    worker_address: str = ""
    # Set on the main machine only: the list of API workers for nginx is written here.
    gateway_workers_file: Path | None = None
    public_api_url: str = "http://localhost:8000"
    meet_access_type: str = "OPEN"  # OPEN: anyone with the link joins, so the bot is not left waiting to be admitted
    # Sign-in by emailed code: "auto" = only when Google sign-in is not configured, "on", or "off".
    email_code: str = "auto"


_VAR = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")


def _variables() -> dict[str, str]:
    """Shared root .env, optional API local overrides, then process environment (highest priority)."""
    from dotenv import dotenv_values

    return {
        **{k: v for k, v in dotenv_values(".env").items() if v},
        **{k: v for k, v in dotenv_values("config/env/api.env").items() if v},
        **os.environ,
    }


def _expand(value: Any, variables: dict[str, str]) -> Any:
    """`${NAME}` inside a config string is replaced by the variable NAME, `${NAME:-fallback}` by the fallback
    when NAME is unset or empty. An unknown name without a fallback is left as written, so the mistake is visible."""
    if isinstance(value, str):
        return _VAR.sub(lambda m: variables.get(m.group(1)) or (m.group(2) if m.group(2) is not None else m.group(0)), value)
    if isinstance(value, dict):
        return {k: _expand(v, variables) for k, v in value.items()}
    return value


def load_config(path: Path) -> dict[str, Any]:
    """config.yaml overrides the demo defaults section by section."""
    config = {k: dict(v) for k, v in DEFAULT_CONFIG.items()}
    if path.exists():
        variables = _variables()
        for key, value in (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).items():
            config[key] = {**config.get(key, {}), **_expand(value or {}, variables)}
    return config
