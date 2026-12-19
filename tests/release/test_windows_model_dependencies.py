"""Regression for WaveCut #1085: resolve nested dependencies without downloads."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.name == "nt", "requires Windows cmd")
class WindowsModelDependenciesTest(unittest.TestCase):
    def test_downloader_follows_dependencies_once(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "NInfer (test)"
            models = archive / "models"
            models.mkdir(parents=True)
            shutil.copy(ROOT / "scripts" / "download-model.bat", archive)
            entries = [("adapter", "base,table"), ("base", "table"), ("table", "-")]
            with (archive / "model-catalog.txt").open("w") as catalog:
                for key, needs in entries:
                    (models / f"{key}.ninfer").write_bytes(b"x")
                    catalog.write(f"{key}|model|local/test|main|{key}.ninfer|1|-|{needs}|-|{key}\n")
            env = {k: v for k, v in os.environ.items() if not k.startswith("NINFER_")}
            result = subprocess.run(
                ["cmd.exe", "/d", "/c", "download-model.bat", "adapter"],
                cwd=archive, env={**env, "NINFER_SKIP_SHA256": "1"},
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(
                [Path(line.removeprefix("Model already present: ")).name
                 for line in result.stdout.splitlines() if line.startswith("Model already present: ")],
                ["adapter.ninfer", "base.ninfer", "table.ninfer"],
            )
