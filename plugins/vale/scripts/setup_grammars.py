#!/usr/bin/env python3
"""Explicitly provision Vale grammars without syncing workspace packages."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from grammars import GRAMMARS, directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('languages', nargs='*', help='Grammar names (default: all supported languages)')
    args = parser.parse_args()
    supported = set(GRAMMARS.values())
    names = sorted(set(args.languages) or supported)
    if not set(names) <= supported:
        parser.error('Choose from ' + ', '.join(sorted(supported)))
    vale = shutil.which('vale')
    if not vale:
        parser.error('Install Vale 3.27 or later.')
    destination = directory().absolute()
    destination.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    if (mirror := env.get('VALE_GRAMMARS_URL')) and '://' not in mirror:
        env['VALE_GRAMMARS_URL'] = str(Path(mirror).expanduser().absolute())
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        stage = Path(tmp)
        (stage / 'styles').mkdir()
        config = stage / '.vale.ini'
        config.write_text('StylesPath = styles\nGrammars = ' + ', '.join(names) +
                          '\n[*]\nBasedOnStyles = Vale\n')
        subprocess.run([vale, '--no-global', '--config', str(config), 'sync'],
                       env=env, cwd=stage, check=True)
        modules = [stage / 'styles/config/grammars' / (name + '.wasm') for name in names]
        if not all(module.is_file() and not module.is_symlink() for module in modules):
            parser.error('Incomplete grammar sync. Check Vale 3.27+ and VALE_GRAMMARS_URL.')
        for module in modules:
            module.replace(destination / module.name)
    print('Installed grammars in', destination)


if __name__ == '__main__':
    main()
