import hashlib
import importlib.util
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / '.github/scripts' / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PUB = load('matrix_publish', 'publish-rtx4090-matrix.py')
SITE = load('matrix_site', 'sync-rtx4090-release-site.py')


class ReleaseMatrixTests(unittest.TestCase):
    def make_assets(self, root, revision):
        for platform, cuda, ext in PUB.VARIANTS:
            base = f'ninfer-{platform}-x64-cuda{cuda}-sm89-{revision[:12]}'
            volume = root / f'{base}.{ext}.001'
            volume.write_bytes(base.encode())
            (root / f'SHA256SUMS-{base}.txt').write_text(
                f'{hashlib.sha256(volume.read_bytes()).hexdigest()}  {volume.name}\n')

    def test_versioned_release_highlights_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            notes = root / "docs" / "releases"
            notes.mkdir(parents=True)
            (notes / "rtx4090-v0.1.11.md").write_text("## Highlights\nQwen4", encoding="utf-8")
            self.assertEqual(PUB.release_highlights("rtx4090-v0.1.11", root), "## Highlights\nQwen4")
            self.assertEqual(PUB.release_highlights("rtx4090-v0.1.10", root), "")
            with self.assertRaises(ValueError):
                PUB.release_highlights("../README", root)

    def test_exact_four_variants_and_checksums(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            revision = 'a' * 40
            self.make_assets(root, revision)
            expected, groups = PUB.verify(root, revision)
            self.assertEqual(len(expected), 8)
            self.assertEqual(len(groups), 4)
            next(root.glob('*.7z.001')).write_bytes(b'changed')
            with self.assertRaises(ValueError):
                PUB.verify(root, revision)

    def test_site_ignores_partial_and_draft_releases(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            self.make_assets(root, 'a' * 40)
            assets = [{'name': p.name, 'size': p.stat().st_size, 'state': 'uploaded',
                       'digest': 'sha256:' + PUB.digest(p)} for p in root.iterdir()]
            stable = {'tag_name': 'rtx4090-v0.1.10', 'assets': assets, 'prerelease': False}
            pre = dict(stable, tag_name='rtx4090-v0.1.11', prerelease=True)
            partial = dict(pre, tag_name='rtx4090-v0.1.12', assets=assets[:-1])
            draft = dict(pre, tag_name='rtx4090-v0.1.13', draft=True)
            rendered = SITE.render([partial, draft, pre, stable])
            self.assertIn('rtx4090-v0.1.11', rendered)
            self.assertIn('rtx4090-v0.1.10', rendered)
            self.assertNotIn('rtx4090-v0.1.12', rendered)
            self.assertNotIn('rtx4090-v0.1.13', rendered)
            page = root / 'index.html'
            page.write_text('<section id="release-downloads"><h2>Windows and Linux downloads</h2></section>')
            SITE.update(page, [stable, pre])
            once = page.read_bytes()
            SITE.update(page, [stable, pre])
            self.assertEqual(once, page.read_bytes())
