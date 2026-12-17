"""Render current complete release matrices while keeping historical qualification evidence."""
import html
import json
from pathlib import Path
import re
import sys

REPO = 'https://github.com/spk-c/ninfer-all-rtx4090'
VARIANTS = (('windows','13.4','7z'), ('windows','12.9','7z'),
            ('linux','13.4','tar.gz'), ('linux','12.9','tar.gz'))
BEGIN = '<!-- GENERATED RELEASE MATRIX BEGIN -->'
END = '<!-- GENERATED RELEASE MATRIX END -->'


def complete(release):
    tag = release.get('tag_name', '')
    if release.get('draft') or not re.fullmatch(r'rtx4090-v\d+\.\d+\.\d+', tag):
        return None
    assets = {a['name']: a for a in release.get('assets', [])}
    rows, revisions = [], set()
    for platform, cuda, ext in VARIANTS:
        prefix = f'ninfer-{platform}-x64-cuda{cuda}-sm89-'
        pattern = re.compile(re.escape(prefix) + r'([a-f0-9]{12})\.' + re.escape(ext) + r'\.(\d{3})$')
        matches = [(pattern.fullmatch(name), name) for name in assets]
        matches = sorted((m.group(1), int(m.group(2)), name) for m, name in matches if m)
        if not matches or [i for _, i, _ in matches] != list(range(1, len(matches)+1)):
            return None
        revisions.update(sha for sha, _, _ in matches)
        manifest = f'SHA256SUMS-{prefix}{matches[0][0]}.txt'
        names = [name for _, _, name in matches]
        if manifest not in assets or any(assets[n].get('state') != 'uploaded' or
                not re.fullmatch(r'sha256:[a-f0-9]{64}', assets[n].get('digest') or '')
                for n in [manifest, *names]):
            return None
        rows.append((platform, cuda, [(n, assets[n]['size']) for n in names], manifest))
    return rows if len(revisions) == 1 else None


def render(releases, de=False):
    candidates = [(r, complete(r)) for r in releases]
    candidates = [(r, rows) for r, rows in candidates if rows is not None]
    candidates.sort(key=lambda pair: tuple(map(int, pair[0]['tag_name'].split('v')[-1].split('.'))), reverse=True)
    chosen = [next(((r, rows) for r, rows in candidates if bool(r.get('prerelease')) == pre), None)
              for pre in (False, True)]
    title = 'Aktuelle vollständige Releases' if de else 'Latest complete releases'
    content = [BEGIN, f'<section id="current-release-matrix"><h2>{title}</h2>']
    for pair in chosen:
        if pair is None:
            continue
        r, rows = pair
        tag = r['tag_name']
        label = ('Vorabversion · GPU-Prüfung ausstehend' if de else 'Prerelease · GPU qualification pending') if r.get('prerelease') else ('Stabile Version · Prüfungsumfang siehe Release-Notes' if de else 'Stable release · see release notes for qualification scope')
        base = f'{REPO}/releases/download/{tag}/'
        content.append(f'<h3>{html.escape(tag)} — {label}</h3><div class="tablewrap"><table><thead><tr><th scope="col">{"Plattform" if de else "Platform"}</th><th scope="col">CUDA</th><th scope="col">Download</th><th scope="col">SHA-256</th></tr></thead><tbody>')
        assets = {a['name']: a for a in r.get('assets', [])}
        def uploaded(name):
            asset = assets.get(name, {})
            return asset.get('state') == 'uploaded' and bool(
                re.fullmatch(r'sha256:[a-f0-9]{64}', asset.get('digest') or ''))
        for platform, cuda, volumes, manifest in rows:
            label = f'{platform.title()} x64 CUDA {cuda}'
            links = []
            for name, size in volumes:
                part = name.rsplit('.', 1)[-1]
                kind = '7-Zip' if platform == 'windows' else 'tar.gz'
                links.append(f'<a href="{base}{name}" aria-label="{label} {kind} part {part}">{kind} {part} ({size/1e6:.0f} MB)</a>')
            checks = f'<a href="{base}{manifest}" aria-label="{label} compact archive SHA-256">SHA-256</a>'
            if platform == 'windows':
                zip_name = volumes[0][0].split('.7z.')[0] + '.zip'
                if uploaded(zip_name) and uploaded('SHA256SUMS.txt'):
                    links.insert(0, f'<a href="{base}{zip_name}" aria-label="{label} ZIP download">ZIP ({assets[zip_name]["size"]/1e6:.0f} MB)</a>')
                    checks += f' / <a href="{base}SHA256SUMS.txt" aria-label="{label} ZIP SHA-256">ZIP SHA-256</a>'
            parts = ' / '.join(links)
            content.append(f'<tr><th scope="row">{platform.title()} x64</th><td>{cuda}</td><td>{parts}</td><td>{checks}</td></tr>')
        content.append(f'</tbody></table></div><p><a href="{REPO}/releases/tag/{tag}">{"Release-Notes und Prüfungsumfang" if de else "Release notes and verification scope"}</a></p>')
    if not any(chosen):
        raise ValueError('No complete release found; preserve website')
    guide = 'Paketmanager (npm, PyPI, WinGet, Scoop, Chocolatey, Docker/GHCR)' if de else 'Package managers (npm, PyPI, WinGet, Scoop, Chocolatey, Docker/GHCR)'
    content.append(f'<p><a href="{REPO}/blob/master/docs/package-managers.md">{guide}</a></p>')
    content.append('</section>' + END)
    return '\n'.join(content)


def update(path, releases):
    de = path.name == 'de.html' or path.name.endswith('-de.html')
    old = path.read_text(encoding='utf-8')
    block = render(releases, de)
    if BEGIN in old:
        if old.count(BEGIN) != 1 or old.count(END) != 1:
            raise ValueError('Unexpected generated block')
        start, end = old.index(BEGIN), old.index(END) + len(END)
        new = old[:start] + block + old[end:]
    else:
        marker = '<section id="release-downloads">'
        if old.count(marker) != 1:
            raise ValueError(f'Missing historical release section: {path}')
        new = old.replace(marker, block + '\n' + marker)
    new = new.replace('<h2>Windows and Linux downloads</h2>', '<h2>v0.1.10 — Windows and Linux downloads</h2>')
    new = new.replace('<h2>Downloads für Windows und Linux</h2>', '<h2>v0.1.10 — Downloads für Windows und Linux</h2>')
    new = new.replace('LATEST STABLE · GPU SMOKE VERIFIED','v0.1.10 · GPU SMOKE VERIFIED').replace('NEW · STABLE','v0.1.10 · STABLE').replace('NEU · STABIL','v0.1.10 · STABIL')
    new = new.replace('Apache-2.0 · CUDA 13.4 · Windows x64','Apache-2.0 · CUDA 12.9/13.4 · Windows/Linux x64').replace('portable Windows binaries and an OpenAI-compatible local API','portable Windows and Linux binaries and an OpenAI-compatible local API').replace('portablen Windows-Binaries und einer lokalen','portablen Windows- und Linux-Binaries und einer lokalen')
    # Do not rewrite historical release evidence or commands until the distribution exists.
    ready = [r for r in releases if not r.get('prerelease') and complete(r) is not None
             and {'release.json', 'ninfer-rtx4090.json', 'ninfer-rtx4090-cuda13.json'}
             <= {a['name'] for a in r.get('assets', []) if a.get('state') == 'uploaded'}]
    if ready:
        version = max((r['tag_name'].removeprefix('rtx4090-v') for r in ready),
                      key=lambda v: tuple(map(int, v.split('.'))))
        start = new.find('<section id="package-managers"')
        if start >= 0:
            end = new.index('</section>', start)
            install = new[start:end]
            install = re.sub(r'(ghcr\.io/spk-c/ninfer-all-rtx4090:v)\d+\.\d+\.\d+(-cuda(?:12\.9|13\.4))',
                             lambda m: m[1] + version + m[2], install)
            install = re.sub(r'(Docker(?: command uses|-Befehl am Beispiel von) v)\d+\.\d+\.\d+',
                             lambda m: m[1] + version, install)
            new = new[:start] + install + new[end:]
    path.write_text(new, encoding='utf-8')


def main():
    pages = json.loads(Path(sys.argv[1]).read_text())
    releases = [r for page in pages for r in page] if pages and isinstance(pages[0], list) else pages
    site = Path(sys.argv[2])
    for name in ('index.html','changelog.html'):
        update(site / name, releases)


if __name__ == '__main__':
    main()
