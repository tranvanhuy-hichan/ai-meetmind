import re
from pathlib import Path
from typing import Any


class PromptLibrary:
    def __init__(self, directory: Path):
        self._directory = Path(directory)

    def render(self, prompt_id: str, variables: dict[str, Any]) -> str:
        path = self._latest(prompt_id)
        text = path.read_text(encoding="utf-8")
        for key, value in variables.items():
            placeholder = "{{" + key + "}}"
            text = text.replace(placeholder, str(value))
        return text

    def _latest(self, prompt_id: str) -> Path:
        pattern = re.compile(rf"^{re.escape(prompt_id)}\.v(\d+)\.md$")
        versions = []
        for path in self._directory.iterdir():
            match = pattern.match(path.name)
            if match is not None:
                version = int(match.group(1))
                versions.append((version, path))

        if not versions:
            raise FileNotFoundError(f"prompt '{prompt_id}' not found in {self._directory}")
        _, latest_path = max(versions)
        return latest_path
