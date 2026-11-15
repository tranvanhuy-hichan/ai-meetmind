"""Keep the dependency direction explicit as the monorepo grows."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / 'apps/api/src/meetmind'


def imported_modules(path):
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def test_application_dependencies_point_inward():
    forbidden = {
        'domain': ('meetmind.api', 'meetmind.infrastructure', 'meetmind.application',
                   'fastapi', 'sqlalchemy', 'httpx', 'meetmind_transcription'),
        'application': ('meetmind.api', 'meetmind.infrastructure', 'fastapi', 'sqlalchemy', 'httpx'),
        'infrastructure': ('meetmind.api',),
    }
    violations = []
    for layer, prefixes in forbidden.items():
        for path in (API / layer).rglob('*.py'):
            for name in imported_modules(path):
                if any(name == prefix or name.startswith(prefix + '.') for prefix in prefixes):
                    violations.append(f'{path.relative_to(ROOT)} imports {name}')
    assert not violations, '\n'.join(violations)


def test_speech_and_transcription_do_not_depend_on_the_meeting_api():
    for folder in ['packages/speech/src', 'services/transcription/src']:
        for path in (ROOT / folder).rglob('*.py'):
            assert not any(name == 'meetmind' or name.startswith('meetmind.') for name in imported_modules(path)), path
