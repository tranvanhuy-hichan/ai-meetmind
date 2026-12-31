from pathlib import Path
import secrets


def values(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}

    found = {}
    for line in path.read_text().splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        found[key] = value
    return found


def put(path: Path, key: str, value: str) -> None:
    lines = []
    if path.exists():
        lines = path.read_text().splitlines()

    kept_lines = [line for line in lines if not line.startswith(key + "=")]
    kept_lines.append(f"{key}={value}")
    path.write_text("\n".join(kept_lines) + "\n")


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    env = root / "infra/config/env/main/main.env"

    token = values(env).get("WHISPER_API_KEY")
    if not token:
        token = secrets.token_urlsafe(32)

    put(env, "WHISPER_API_KEY", token)
    put(root / "infra/config/env/api/api.env", "WHISPER_API_KEY", token)
    print("Local Whisper token configured in infra/config/env/main/main.env and infra/config/env/api/api.env")


if __name__ == "__main__":
    main()
