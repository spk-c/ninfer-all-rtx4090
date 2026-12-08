import copy
import importlib.util
from pathlib import Path
import sys
import unittest

PACKAGING = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGING))
try:
    spec = importlib.util.spec_from_file_location("publish_wingetcreate", PACKAGING / "publish_wingetcreate.py")
    publisher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publisher)
finally:
    sys.path.remove(str(PACKAGING))


class WinGetCreateTests(unittest.TestCase):
    def setUp(self):
        root = "ninfer-windows-x64-cuda12.9-sm89-abcdef012345"
        self.asset = {
            "name": root + ".zip",
            "browser_download_url": f"https://github.com/{publisher.REPO}/releases/download/rtx4090-v1.2.3/{root}.zip",
            "digest": "sha256:" + "a" * 64,
        }
        self.release = {"draft": False, "prerelease": False,
                        "tag_name": "rtx4090-v1.2.3", "assets": [self.asset]}
        self.manifest = {
            "InstallerType": "zip",
            "NestedInstallerType": "portable",
            "ArchiveBinariesDependOnPath": True,
            "Dependencies": {"PackageDependencies": [{"PackageIdentifier": "Microsoft.VCRedist.2015+.x64"}]},
            "Installers": [{"Architecture": "x64", "InstallerUrl": self.asset["browser_download_url"],
                            "InstallerSha256": "A" * 64,
                            "NestedInstallerFiles": [{"RelativeFilePath": f"{root}/{cmd}.exe",
                                                       "PortableCommandAlias": cmd} for cmd in publisher.COMMANDS]}],
        }

    def test_select_exact_stable_asset(self):
        self.assertEqual(publisher.select_asset(self.release, "1.2.3"), self.asset)
        for key in ("draft", "prerelease"):
            with self.assertRaises(ValueError):
                publisher.select_asset(dict(self.release, **{key: True}), "1.2.3")
        with self.assertRaises(ValueError):
            publisher.select_asset(dict(self.release, assets=[]), "1.2.3")
        with self.assertRaises(ValueError):
            publisher.select_asset(self.release, "1.2.4")

    def test_valid_manifest(self):
        publisher.validate_installer(self.manifest, self.asset)
        data = copy.deepcopy(self.manifest)
        for key in ("InstallerType", "NestedInstallerType", "ArchiveBinariesDependOnPath", "Dependencies"):
            data["Installers"][0][key] = data.pop(key)
        for f in data["Installers"][0]["NestedInstallerFiles"]:
            f["RelativeFilePath"] = f["RelativeFilePath"].replace("/", chr(92))
        publisher.validate_installer(data, self.asset)

    def test_reject_regressions(self):
        for key in ("ArchiveBinariesDependOnPath", "Dependencies", "NestedInstallerType"):
            data = copy.deepcopy(self.manifest)
            data.pop(key)
            with self.assertRaises(ValueError):
                publisher.validate_installer(data, self.asset)
        for key, value in (("InstallerSha256", "B" * 64), ("Architecture", "arm64"),
                           ("InstallerUrl", "https://example.com/file.zip"),
                           ("NestedInstallerFiles", [])):
            data = copy.deepcopy(self.manifest)
            data["Installers"][0][key] = value
            with self.assertRaises(ValueError):
                publisher.validate_installer(data, self.asset)
        data = copy.deepcopy(self.manifest)
        data["Installers"][0]["NestedInstallerFiles"][0]["RelativeFilePath"] = "old/ninfer.exe"
        with self.assertRaises(ValueError):
            publisher.validate_installer(data, self.asset)
