#!/usr/bin/env python3
"""Download a pinned Vale binary into a caller-selected CI directory."""
import hashlib
import io
from pathlib import Path
import platform
import sys
import tarfile
import urllib.request

CHECKSUMS = {
    ('Linux', 'x86_64'): ('Linux_64-bit', 'ef04b950da574cc8eda6bc51293e49efae84026a6a8df7928a7f8ca0333af706'),
    ('Darwin', 'arm64'): ('macOS_arm64', 'a233d15282f7853ec3ffe6803ba6343e9c1278446e899a755cc4b01fe44b017e'),
    ('Darwin', 'x86_64'): ('macOS_64-bit', 'a04a27ebb579c58e6d33e283ad56a85bd01d695c2e1d5b8aa0c2b1594505ecb5'),
}
name, checksum = CHECKSUMS[(platform.system(), platform.machine())]
url = f'https://github.com/vale-cli/vale/releases/download/v3.33.2/vale_3.33.2_{name}.tar.gz'
with urllib.request.urlopen(url, timeout=30) as response:
    archive = response.read()
if hashlib.sha256(archive).hexdigest() != checksum:
    raise SystemExit('Vale checksum mismatch')
target = Path(sys.argv[1])
target.mkdir(parents=True, exist_ok=True)
with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
    member = next(m for m in tar.getmembers() if m.isfile() and m.name == 'vale')
    (target / 'vale').write_bytes(tar.extractfile(member).read())
(target / 'vale').chmod(0o755)
print(f'Installed verified Vale 3.33.2 to {target}')
