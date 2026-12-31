import pathlib
import sys


def main() -> None:
    path = pathlib.Path(sys.argv[1])
    key = sys.argv[2]
    value = sys.argv[3]

    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    if path.exists():
        lines = path.read_text().splitlines()

    _set_line(lines, key, value)
    path.write_text("\n".join(lines) + "\n")


def _set_line(lines: list[str], key: str, value: str) -> None:
    for position, line in enumerate(lines):
        if line.startswith(key + "="):
            lines[position] = f"{key}={value}"
            return
    lines.append(f"{key}={value}")


if __name__ == "__main__":
    main()
