import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location('verify_package',
    Path(__file__).resolve().parents[2] / '.github/scripts/verify-sm89-gpu-package.py')
VERIFY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFY)


class LinuxGpuPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dist = Path(self.temp.name)
        self.revision = 'abcdef0123456789' * 2 + 'abcdef01'
        self.toolkit = '13.4.3'
        self.name = f'ninfer-linux-x64-cuda13.4-sm89-{self.revision[:12]}'
        self.info = self.dist / self.name / 'BUILD-INFO.json'
        self.info.parent.mkdir()
        self.metadata = dict(source_revision=self.revision, cuda='13.4',
                             architectures=['89'], platform='linux-x64', modified_sources=False)
        self.info.write_text(json.dumps(self.metadata))
        self.manifest = self.dist / f'SHA256SUMS-{self.name}.txt'
        self.volume = self.dist / f'{self.name}.tar.gz.001'
        self.volume.write_bytes(b'archive')
        self.manifest.write_text(f'{hashlib.sha256(b"archive").hexdigest()}  {self.volume.name}\n')

    def test_exact_package(self):
        VERIFY.verify(self.dist, self.revision, self.toolkit)

    def test_corrupt_volume_is_rejected(self):
        self.volume.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            VERIFY.verify(self.dist, self.revision, self.toolkit)

    def test_wrong_identity_is_rejected(self):
        for key, value in (('source_revision', '0' * 40), ('cuda', '12.9'),
                           ('architectures', ['86']), ('platform', 'windows-x64'),
                           ('modified_sources', True)):
            with self.subTest(key=key):
                self.info.write_text(json.dumps(self.metadata | {key: value}))
                with self.assertRaises(ValueError):
                    VERIFY.verify(self.dist, self.revision, self.toolkit)

    def test_missing_extra_or_duplicate_volume_is_rejected(self):
        extra = self.dist / f'{self.name}.tar.gz.002'
        extra.write_bytes(b'extra')
        with self.assertRaises(ValueError):
            VERIFY.verify(self.dist, self.revision, self.toolkit)
        extra.unlink()
        line = self.manifest.read_text()
        self.manifest.write_text(line * 2)
        with self.assertRaises(ValueError):
            VERIFY.verify(self.dist, self.revision, self.toolkit)
        self.manifest.write_text(line)
        self.volume.unlink()
        with self.assertRaises(ValueError):
            VERIFY.verify(self.dist, self.revision, self.toolkit)

    def test_manifest_path_traversal_is_rejected(self):
        self.manifest.write_text('0' * 64 + '  ../anything\n')
        with self.assertRaises(ValueError):
            VERIFY.verify(self.dist, self.revision, self.toolkit)

    def test_cuda12_identity(self):
        name = f'ninfer-linux-x64-cuda12.9-sm89-{self.revision[:12]}'
        self.info.parent.rename(self.dist / name)
        (self.dist / name / 'BUILD-INFO.json').write_text(json.dumps(self.metadata | {'cuda': '12.9'}))
        volume = self.dist / f'{name}.tar.gz.001'
        self.volume.rename(volume)
        self.manifest.unlink()
        (self.dist / f'SHA256SUMS-{name}.txt').write_text(
            f'{hashlib.sha256(b"archive").hexdigest()}  {volume.name}\n')
        VERIFY.verify(self.dist, self.revision, '12.9.2')
