"""Generate a shared local Whisper token without printing it or overwriting an existing token."""
from pathlib import Path
import secrets


def values(path: Path) -> dict[str, str]:
    return dict(line.split("=", 1) for line in path.read_text().splitlines()
                if line and not line.startswith("#") and "=" in line) if path.exists() else {}


def put(path: Path, key: str, value: str) -> None:
    lines = path.read_text().splitlines() if path.exists() else []
    lines = [line for line in lines if not line.startswith(key + "=")]
    path.write_text("\n".join([*lines, f"{key}={value}"]) + "\n")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    env = root / ".env"
    token = values(env).get("WHISPER_API_KEY") or secrets.token_urlsafe(32)
    put(env, "WHISPER_API_KEY", token)
    put(root / "config/env/api.env", "WHISPER_API_KEY", token)
    print("Local Whisper token configured in .env and config/env/api.env")
