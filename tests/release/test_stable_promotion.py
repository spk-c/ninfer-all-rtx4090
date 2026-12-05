"""Offline checks for the reusable stable-promotion asset gate."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / ".github/scripts/promote-rtx4090-stable.py"
spec = importlib.util.spec_from_file_location("stable_promotion", SCRIPT)
promotion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(promotion)


class StablePromotionTests(unittest.TestCase):
    def setUp(self):
        self.revision = "a" * 40
        self.release = {"tag_name": "rtx4090-v0.1.15", "assets": []}
        self.manifests = {}
        for platform, cuda, ext in promotion.VARIANTS:
            base = f"ninfer-{platform}-x64-cuda{cuda}-sm89-{self.revision[:12]}"
            volume = f"{base}.{ext}.001"
            manifest = f"SHA256SUMS-{base}.txt"
            digest = hashlib.sha256(volume.encode()).hexdigest()
            content = f"{digest}  {volume}\n".encode()
            self.manifests[manifest] = content
            for name, size, checksum in (
                    (volume, 100, digest),
                    (manifest, len(content), hashlib.sha256(content).hexdigest())):
                self.release["assets"].append({
                    "name": name, "size": size, "digest": "sha256:" + checksum,
                    "state": "uploaded",
                })

    def download(self, *args):
        name = args[args.index("--pattern") + 1]
        directory = Path(args[args.index("--dir") + 1])
        (directory / name).write_bytes(self.manifests[name])

    def validate(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(promotion, "gh", self.download):
            promotion.validate_assets(self.release, self.revision, Path(tmp))

    def test_complete_native_assets(self):
        self.validate()

    def test_wrong_digest(self):
        self.release["assets"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ValueError, "Volume checksum mismatch"):
            self.validate()

    def test_missing_volume(self):
        self.release["assets"].pop(0)
        with self.assertRaisesRegex(ValueError, "Missing or incomplete volumes"):
            self.validate()

    def test_unexpected_asset(self):
        self.release["assets"].append({"name": "unrelated.zip"})
        with self.assertRaisesRegex(ValueError, "Unexpected prerelease assets"):
            self.validate()

    def test_bad_version(self):
        with self.assertRaises(ValueError):
            promotion.version("master")


if __name__ == "__main__":
    unittest.main()
