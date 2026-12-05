import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import release_notes as notes


class ReleaseNotesTests(unittest.TestCase):
    def assets(self):
        result = {}
        for system in ("windows", "linux"):
            for cuda in notes.CUDA:
                stem = f"ninfer-{system}-x64-cuda{cuda}-sm89-abcdef012345"
                names = ["SHA256SUMS-" + stem + ".txt",
                         stem + (".7z.001" if system == "windows" else ".tar.gz.001")]
                if system == "windows":
                    names.append(stem + ".zip")
                for name in names:
                    result[name] = {"state": "uploaded", "digest": "sha256:" + "a" * 64, "size": 600_000_000}
        return result

    def test_six_binary_checksums_and_download_links(self):
        assets = self.assets()
        section, sums = notes.render("rtx4090-v1.2.3", assets)
        self.assertEqual(len(sums.splitlines()), 6)
        self.assertIn("600 MB", section)
        self.assertIn("ninfer-rtx4090@1.2.3", section)
        for name in assets:
            self.assertIn(name, section)
            self.assertEqual(name in sums, not name.startswith("SHA256SUMS-"))
        self.assertIn("/blob/rtx4090-v1.2.3/", section)

    def test_preserve_qualification_and_highlights(self):
        section, _ = notes.render("rtx4090-v1.2.3", self.assets())
        body = "Qualification pending\n" + notes.START + "\nold\n" + notes.END + "\nHighlights"
        result = notes.replace_section(body, section)
        self.assertTrue(result.startswith("Qualification pending\n"))
        self.assertTrue(result.endswith("\nHighlights"))
        self.assertEqual(notes.replace_section(result, section), result)
        with self.assertRaises(ValueError):
            notes.replace_section(notes.START + notes.START + notes.END, section)

    def test_reject_incomplete_assets(self):
        assets = self.assets()
        name = next(n for n in assets if n.endswith(".zip"))
        assets[name]["digest"] = None
        with self.assertRaises(ValueError):
            notes.render("rtx4090-v1.2.3", assets)

    def test_multiple_volumes(self):
        assets = self.assets()
        name = next(n for n in assets if n.endswith(".tar.gz.001"))
        assets[name[:-3] + "002"] = dict(assets[name])
        section, sums = notes.render("rtx4090-v1.2.3", assets)
        self.assertEqual(len(sums.splitlines()), 7)
        self.assertIn("1,200 MB", section)
