"""Verify the complete release matrix before exposing a GPU-unverified prerelease."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

VARIANTS = (('windows', '13.4', '7z'), ('windows', '12.9', '7z'),
            ('linux', '13.4', 'tar.gz'), ('linux', '12.9', 'tar.gz'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(root, revision):
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Invalid source revision')
    expected = {}
    groups = []
    for platform, cuda, ext in VARIANTS:
        base = f'ninfer-{platform}-x64-cuda{cuda}-sm89-{revision[:12]}'
        manifest = root / f'SHA256SUMS-{base}.txt'
        volumes = sorted(root.glob(f'{base}.{ext}.*'))
        if not volumes or [p.name for p in volumes] != [
                f'{base}.{ext}.{i:03d}' for i in range(1, len(volumes) + 1)]:
            raise ValueError(f'Incomplete volumes: {base}')
        rows = [line.split() for line in manifest.read_text().splitlines() if line.strip()]
        if len(rows) != len(volumes):
            raise ValueError(f'Incomplete manifest: {base}')
        for row, path in zip(rows, volumes):
            if row != [digest(path), path.name]:
                raise ValueError(f'Checksum mismatch: {path.name}')
        for path in [manifest, *volumes]:
            expected[path.name] = (path.stat().st_size, 'sha256:' + digest(path))
        groups.append((platform, cuda, manifest, volumes))
    if {p.name for p in root.iterdir()} != set(expected):
        raise ValueError('Unexpected release asset')
    return expected, groups


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True)


def release_highlights(tag, root=Path(".")):
    if not re.fullmatch(r'rtx4090-v\d+\.\d+\.\d+', tag):
        raise ValueError('Invalid release notes tag')
    notes = root / 'docs' / 'releases' / f'{tag}.md'
    return notes.read_text(encoding='utf-8').strip() if notes.is_file() else ''


def main():
    root = Path(sys.argv[1])
    tag, revision = os.environ['RELEASE_TAG'], os.environ['SOURCE_REVISION']
    repo = os.environ['GITHUB_REPOSITORY']
    if repo != 'spk-c/ninfer-all-rtx4090' or not re.fullmatch(r'rtx4090-v\d+\.\d+\.\d+', tag):
        raise ValueError('Invalid release target')
    expected, groups = verify(root, revision)
    remote = subprocess.check_output(['git', 'ls-remote', f'https://github.com/{repo}.git',
                                      f'refs/tags/{tag}', f'refs/tags/{tag}^{{}}'], text=True)
    refs = {ref: sha for sha, ref in map(str.split, remote.splitlines())}
    if refs.get(f'refs/tags/{tag}^{{}}', refs.get(f'refs/tags/{tag}')) != revision:
        raise ValueError('Release tag changed')
    if subprocess.run(['gh', 'release', 'view', tag, '-R', repo],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        raise ValueError('Release already exists; never overwrite')
    notes = [f'# NInfer RTX 4090 {tag}', '', f'Source: {revision}. Native SM89.',
             '', '**GPU-unverified prerelease.** Separate real RTX 4090 inference verification is required before stable promotion.',
             '', 'All four variants passed hosted build, package, loader and checksum verification. Windows CUDA 13.4 also ran CPU CTest.',
             '', '<!-- rtx4090-downloads:start -->', '## Downloads', '',
             '| Platform | CUDA | Archive | Total size | SHA-256 manifest |', '| --- | --- | --- | --- | --- |']
    url = f'https://github.com/{repo}/releases/download/{tag}/'
    for platform, cuda, manifest, volumes in groups:
        parts = ' Â· '.join(f'[{p.name.rsplit(".", 1)[-1]}]({url}{p.name})' for p in volumes)
        size = sum(p.stat().st_size for p in volumes) / 1_000_000
        notes.append(f'| {platform.title()} x64 | {cuda} | {parts} | {size:,.0f} MB | [SHA-256]({url}{manifest.name}) |')
    notes += ['', 'Choose one OS/CUDA variant. Prefer CUDA 13.4 with a compatible driver; use 12.9 if needed. Download every numbered part of the selected archive.',
              '', 'Windows: extract .7z.001 using 7-Zip; install the Visual C++ 2022 x64 runtime. Linux: Debian 13 (glibc 2.41 or newer) plus required system libraries; concatenate parts in order and pipe to tar -xz.',
              '', 'A compatible NVIDIA driver is required; CUDA runtime libraries are bundled. Model weights are separate. System RAM and VRAM requirements depend on the artifact and context.',
              '', f'[Installation guide](https://github.com/{repo}/blob/{tag}/docs/package-managers.md)',
              '<!-- rtx4090-downloads:end -->']
    highlights = release_highlights(tag)
    if highlights:
        notes.extend(['', highlights.replace(f'https://github.com/{repo}/blob/master/',
                                              f'https://github.com/{repo}/blob/{tag}/')])
    Path('matrix-release-notes.md').write_text('\n'.join(notes) + '\n', encoding='utf-8')
    gh('release', 'create', tag, '-R', repo, '--verify-tag', '--draft', '--prerelease',
       '--title', f'NInfer RTX 4090 {tag} - Windows/Linux CUDA 12.9/13.4 (GPU unverified)',
       '--notes-file', 'matrix-release-notes.md', *[str(root / name) for name in sorted(expected)])
    uploaded = json.loads(gh('release', 'view', tag, '-R', repo, '--json', 'isDraft,isPrerelease,assets'))
    actual = {a['name']: (a['size'], a['digest']) for a in uploaded['assets']}
    if not uploaded['isDraft'] or not uploaded['isPrerelease'] or actual != expected:
        raise ValueError('Remote verification failed; leave release draft')
    gh('release', 'edit', tag, '-R', repo, '--draft=false', '--prerelease', '--latest=false')
    print(f'Published {tag}: {len(expected)} assets verified; still GPU-unverified.')


if __name__ == '__main__':
    main()
