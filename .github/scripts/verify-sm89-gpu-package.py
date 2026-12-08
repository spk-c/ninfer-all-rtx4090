#!/usr/bin/env python3
'''Verify the original SM89 Linux package without rebuilding it.'''
import hashlib
import json
from pathlib import Path
import re
import sys


def verify(dist, revision, toolkit):
    if not re.fullmatch(r'[0-9a-f]{40}', revision) or toolkit not in ('12.9.2', '13.4.3'):
        raise ValueError('Invalid source revision or CUDA toolkit')
    cuda = toolkit.rsplit('.', 1)[0]
    name = f'ninfer-linux-x64-cuda{cuda}-sm89-{revision[:12]}'
    info = json.loads((dist / name / 'BUILD-INFO.json').read_text(encoding='utf-8'))
    if (info.get('source_revision') != revision or info.get('cuda') != cuda
            or info.get('architectures') != ['89'] or info.get('platform') != 'linux-x64'
            or info.get('modified_sources') is not False):
        raise ValueError('Package source/toolkit identity mismatch')
    manifest = dist / f'SHA256SUMS-{name}.txt'
    entries = {}
    for line in manifest.read_text(encoding='utf-8').splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  (' + re.escape(name) + r'\.tar\.gz\.([0-9]{3}))', line)
        if not match or match[2] in entries:
            raise ValueError('Invalid or duplicate archive checksum entry')
        entries[match[2]] = (int(match[3]), match[1])
    actual = {p.name for p in dist.glob('*.tar.gz.*')}
    if (not entries or set(entries) != actual
            or sorted(n for n, _ in entries.values()) != list(range(1, len(entries)+1))):
        raise ValueError('Incomplete or unexpected archive volume set')
    for filename, (_, expected) in entries.items():
        with (dist / filename).open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                raise ValueError(f'Checksum mismatch: {filename}')
    print(f'Verified {len(entries)} Linux SM89 archive volumes, CUDA {cuda}, revision {revision}')


if __name__ == '__main__':
    verify(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
