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


# In modules/ the end of a file's name says which layer it is: what each layer must never import
_SERVICE_RULE = ('meetmind.api', 'meetmind.infrastructure', 'fastapi', 'sqlalchemy', 'httpx')
_MODULE_RULES = {
    'controller': ('sqlalchemy', '_repository'),
    'service': _SERVICE_RULE + ('_controller', '_repository'),
    'model': _SERVICE_RULE + ('_controller', '_repository', '_service'),
    'mapper': _SERVICE_RULE + ('_controller', '_repository', '_service'),
    'ports': _SERVICE_RULE + ('_controller', '_repository', '_service'),
    'schema': ('meetmind', 'sqlalchemy'),
    'repository': ('meetmind.api', 'fastapi', '_controller', '_service'),
}


def test_module_files_are_named_after_their_layer_and_keep_to_it():
    violations = []
    for path in (API / 'modules').rglob('*.py'):
        if path.name == '__init__.py':
            continue
        layer = path.stem.rsplit('_', 1)[-1]
        if layer not in _MODULE_RULES:
            violations.append(f'{path.relative_to(ROOT)}: the name must end in one of {sorted(_MODULE_RULES)}')
            continue
        for name in imported_modules(path):
            for rule in _MODULE_RULES[layer]:
                is_layer = rule.startswith('_') and name.startswith('meetmind.') and name.endswith(rule)
                if is_layer or name == rule or name.startswith(rule + '.'):
                    violations.append(f'{path.relative_to(ROOT)} imports {name}')
    assert not violations, '\n'.join(violations)


def test_common_knows_no_feature():
    for path in (API / 'common').rglob('*.py'):
        for name in imported_modules(path):
            is_ours = name.startswith('meetmind.')
            assert not is_ours or name.startswith(('meetmind.common', 'meetmind.domain.errors')), f'{path.name} imports {name}'
