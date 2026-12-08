import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("generate", Path(__file__).resolve().parents[1] / "generate.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

class DistributionTests(unittest.TestCase):
    def test_asset_set_and_missing_part(self):
        prefix = "ninfer-windows-x64-cuda13.4-sm89-abcdef012345"
        assets = [f"SHA256SUMS-{prefix}.txt", prefix+".7z.001"]
        self.assertEqual(g.asset_set(assets,"windows","13.4")[0],prefix)
        with self.assertRaises(ValueError):
            g.asset_set(assets+[prefix+".7z.003"],"windows","13.4")
    def test_manager_versions_and_hashes(self):
        variants={}
        for system in ("windows","linux"):
            for cuda in g.CUDA:
                root=f"ninfer-{system}-x64-cuda{cuda}-sm89-abcdef012345"
                variants[system+"-"+cuda]={"root":root,"parts":[g.part("rtx4090-v1.2.3",root+".zip",123,"a"*64)]}
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"dist"
            manifest={"version":"1.2.3","tag":"rtx4090-v1.2.3","variants":variants}
            g.make_managers(out,manifest)
            self.assertEqual(json.loads((out/"npm/package.json").read_text())["version"],"1.2.3")
            self.assertEqual(json.loads((out/"python/ninfer_rtx4090/release.json").read_text()),manifest)
            self.assertIn('version = "1.2.3"', (out/"python/pyproject.toml").read_text())
            self.assertEqual(json.loads((out/"scoop/ninfer-rtx4090.json").read_text())["architecture"]["64bit"]["hash"],"a"*64)
            winget = (out/"winget/SPKC.NInferRTX4090.installer.yaml").read_text()
            self.assertIn("A"*64, winget)
            self.assertIn("ArchiveBinariesDependOnPath: true\n", winget)
            self.assertIn("Dependencies:\n  PackageDependencies:\n    - PackageIdentifier: Microsoft.VCRedist.2015+.x64\n", winget)
            for command in g.COMMANDS:
                self.assertIn(f"/{command}.exe\n", winget)
                self.assertIn(f"PortableCommandAlias: {command}\n", winget)
            self.assertIn("a"*64,(out/"chocolatey/tools/chocolateyinstall.ps1").read_text())
    def test_manifest_validation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            part=root/"x.001"; part.write_bytes(b"test")
            manifest=root/"SHA256SUMS.txt"; manifest.write_text(g.digest(part)+"  x.001\n")
            g.verify_manifest(manifest,[part])
            part.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                g.verify_manifest(manifest,[part])
