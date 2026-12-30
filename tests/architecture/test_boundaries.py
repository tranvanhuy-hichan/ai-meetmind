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


_OUTSIDE = ('fastapi', 'sqlalchemy', 'httpx')
_INNER = ('meetmind.app', 'meetmind.integrations') + _OUTSIDE

# A small module keeps one file per layer (service.py). Once it needs a folder, every layer is one (services/access.py).
# The rules say what each layer must never import.
# A rule starting with "_" means "a file of that layer, in any module".
_MODULE_RULES = {
    'controller': ('sqlalchemy', '_repository'),
    'service': _INNER + ('_controller', '_repository'),
    'model': _INNER + ('_controller', '_repository', '_service'),
    'mapper': _INNER + ('_controller', '_repository', '_service'),
    'ports': _INNER + ('_controller', '_repository', '_service'),
    'schema': ('meetmind', 'sqlalchemy'),
    'repository': ('meetmind.app', 'fastapi', '_controller', '_service'),
}


_LAYER_FOLDERS = {'controllers': 'controller', 'services': 'service',
                  'repositories': 'repository', 'models': 'model', 'mappers': 'mapper',
                  'ports': 'ports', 'schemas': 'schema'}


def layer_of(name):
    parts = name.split('.')
    for part in parts:
        if part in _LAYER_FOLDERS:
            return _LAYER_FOLDERS[part]
    return parts[-1].rsplit('_', 1)[-1]


def breaks(name, rule):
    if rule.startswith('_'):
        return name.startswith('meetmind.modules.') and layer_of(name) == rule[1:]
    return name == rule or name.startswith(rule + '.')


def test_module_files_are_placed_by_layer_and_keep_to_it():
    violations = []
    for path in (API / 'modules').rglob('*.py'):
        if path.name == '__init__.py':
            continue
        layer = layer_of('.'.join(path.relative_to(API).with_suffix('').parts))
        if layer not in _MODULE_RULES:
            violations.append(f'{path.relative_to(ROOT)}: no known layer, expected one of {sorted(_MODULE_RULES)}')
            continue
        for name in imported_modules(path):
            if any(breaks(name, rule) for rule in _MODULE_RULES[layer]):
                violations.append(f'{path.relative_to(ROOT)} imports {name}')
    assert not violations, '\n'.join(violations)


def test_a_module_is_either_flat_or_all_folders():
    for module in (API / 'modules').iterdir():
        files = [path.stem for path in module.glob('*.py') if path.name != '__init__.py']
        if any((module / folder).is_dir() for folder in _LAYER_FOLDERS):
            assert not files, f'{module.name}: move {files} into layer folders'
        layers = [layer_of(name) for name in files]
        repeated = sorted({layer for layer in layers if layers.count(layer) > 1})
        assert not repeated, f'{module.name}: move the {repeated} files into a folder'


def test_common_knows_no_feature():
    for path in (API / 'common').rglob('*.py'):
        for name in imported_modules(path):
            assert not name.startswith('meetmind.') or name.startswith('meetmind.common'), f'{path.name} imports {name}'


def test_integrations_do_not_depend_on_the_application():
    for path in (API / 'integrations').rglob('*.py'):
        assert not any(breaks(name, 'meetmind.app') for name in imported_modules(path)), path


def test_speech_and_transcription_do_not_depend_on_the_meeting_api():
    for folder in ['packages/speech/src', 'services/transcription/src']:
        for path in (ROOT / folder).rglob('*.py'):
            assert not any(name == 'meetmind' or name.startswith('meetmind.') for name in imported_modules(path)), path
