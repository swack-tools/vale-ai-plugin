"""Vale's source format mapping and persistent, read-only runtime lookup."""
import os
import shlex
from pathlib import Path

GRAMMARS = {
    'rs': 'rust', 'py': 'python', 'sh': 'bash', 'pl': 'bash',
    'js': 'javascript', 'jsx': 'javascript', 'ts': 'typescript', 'tsx': 'tsx',
    'go': 'go', 'c': 'c', 'h': 'cpp', 'cpp': 'cpp', 'hpp': 'cpp',
    'java': 'java', 'css': 'css',
}
SETUP = shlex.quote(str(Path(__file__).resolve().with_name('setup_grammars.py')))
HINT = f'Skipped source files with missing grammars. Run python3 {SETUP}'


def grammar(name, policy):
    ext = Path(name).suffix[1:]
    return GRAMMARS.get(policy.formats.get(ext, ext).lower())


def directory():
    if location := os.environ.get('VALE_GRAMMARS_PATH'):
        return Path(location).expanduser().absolute()
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share') / 'vale-plugin/grammars'


def installed(language, config):
    filename = language + '.wasm'
    return any((base / filename).is_file() for base in
               (config / 'styles/config/grammars', directory()))
