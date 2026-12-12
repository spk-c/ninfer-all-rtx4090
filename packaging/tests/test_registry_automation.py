import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


registry = load("registry_status", "packaging/registry_status.py")
g = load("generate", "packaging/generate.py")
site = load("site_sync", ".github/scripts/sync-rtx4090-release-site.py")


class RegistryTests(unittest.TestCase):
    def test_exact_npm_and_missing(self):
        with patch.object(registry, "json_request", return_value={"name":"ninfer-rtx4090","version":"1.2.3"}):
            self.assertEqual(registry.status("npm", "1.2.3"), "public")
        with patch.object(registry, "json_request", return_value=None):
            self.assertEqual(registry.status("npm", "1.2.3"), "missing")
        with patch.object(registry, "json_request", return_value={"name":"ninfer-rtx4090","version":"1.2.4"}):
            with self.assertRaises(ValueError):
                registry.status("npm", "1.2.3")

    def test_pypi_partial(self):
        data = {"info":{"version":"1.2.3"},"urls":[{"packagetype":"bdist_wheel"}]}
        with patch.object(registry, "json_request", return_value=data):
            self.assertEqual(registry.status("pypi", "1.2.3"), "incomplete")
            data["urls"].append({"packagetype":"sdist"})
            self.assertEqual(registry.status("pypi", "1.2.3"), "public")

    def test_chocolatey_pending_not_public(self):
        xml = b"<entry><Version>1.2.3</Version><IsApproved>false</IsApproved><PackageStatus>Submitted</PackageStatus></entry>"
        with patch.object(registry, "request", return_value=xml):
            self.assertEqual(registry.status("chocolatey", "1.2.3"), "submitted")
        with patch.object(registry, "request", return_value=xml.replace(b"Submitted",b"Rejected")):
            self.assertEqual(registry.status("chocolatey", "1.2.3"), "review-rejected")

    def test_chocolatey_moderation_substates(self):
        for state, submission, test, expected in (
            ("Exempted", "Waiting", "Passing", "review-waiting"),
            ("Submitted", "Waiting", "Passing", "review-waiting"),
            ("Exempted", "Ready", "Passing", "submitted"),
            ("Submitted", "Pending", "Unknown", "submitted"),
            ("Submitted", "Responded", "Passing", "submitted"),
            ("Submitted", "Updated", "Passing", "submitted"),
            ("Rejected", "Ready", "Passing", "review-rejected"),
            ("Submitted", "Ready", "Failing", "review-failed"),
            ("Exempted", "Unexpected", "Passing", "review-unknown"),
            ("Exempted", "", "Passing", "review-unknown"),
        ):
            with self.subTest(state=state, submission=submission, test=test):
                xml = (f"<entry><Version>1.2.3</Version><IsApproved>false</IsApproved>"
                       f"<PackageStatus>{state}</PackageStatus>"
                       f"<PackageSubmittedStatus>{submission}</PackageSubmittedStatus>"
                       f"<PackageTestResultStatus>{test}</PackageTestResultStatus></entry>").encode()
                with patch.object(registry, "request", return_value=xml):
                    result = registry.status("chocolatey", "1.2.3")
                    self.assertEqual(result, expected)
                    self.assertEqual(registry.accepted_status("chocolatey", result),
                                     expected == "submitted")
                with patch.object(registry, "request",
                                  return_value=xml.replace(b"IsApproved>false", b"IsApproved>true")):
                    self.assertEqual(registry.status("chocolatey", "1.2.3"), "public")

    def test_chocolatey_initial_review_defers_only_missing_new_version(self):
        initial = b"<entry><Version>0.1.10</Version><IsApproved>false</IsApproved><PackageStatus>Submitted</PackageStatus></entry>"
        empty = b'<feed xmlns="http://www.w3.org/2005/Atom"/>'
        approved = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry/></feed>'
        with patch.object(registry, "request", side_effect=[None, initial, empty]):
            self.assertEqual(registry.status("chocolatey", "0.1.12"), registry.CHOCO_DEFERRED)
        with patch.object(registry, "request", side_effect=[None, initial, approved]):
            self.assertEqual(registry.status("chocolatey", "0.1.12"), "missing")
        with patch.object(registry, "request", side_effect=[None, initial.replace(b"Submitted", b"Rejected")]):
            self.assertEqual(registry.status("chocolatey", "0.1.12"), "missing")
        with patch.object(registry, "request", return_value=None):
            self.assertEqual(registry.status("chocolatey", "0.1.10"), "missing")
        with patch.object(registry, "request", side_effect=[None, initial, None]):
            self.assertEqual(registry.status("chocolatey", "0.1.12"), "missing")
        with patch.object(registry, "request", side_effect=[None, initial, b"<unexpected/>"]):
            with self.assertRaises(ValueError):
                registry.status("chocolatey", "0.1.12")
        self.assertTrue(registry.accepted_status("chocolatey", registry.CHOCO_DEFERRED))
        self.assertFalse(registry.accepted_status("npm", registry.CHOCO_DEFERRED))
        self.assertFalse(registry.accepted_status("chocolatey", "missing"))
        self.assertFalse(registry.accepted_status("chocolatey", "review-rejected"))

    def test_winget_existing(self):
        with patch.object(registry, "github", side_effect=[None,[{"state":"open"}]]):
            self.assertEqual(registry.status("winget", "1.2.3"), "submitted")
        with patch.object(registry, "github", return_value=[{"name":"manifest.yaml"}]):
            self.assertEqual(registry.status("winget", "1.2.3"), "catalog-merged")

    def test_winget_create_existing_and_closed(self):
        title = "Update: SPKC.NInferRTX4090 to 1.2.3"
        refs = [{"ref": "refs/heads/SPKC.NInferRTX4090-1.2.3-abc"}]
        with patch.object(registry, "github", side_effect=[None, [], refs, [{"state": "open"}]]):
            self.assertEqual(registry.status("winget", "1.2.3"), "submitted")
        with patch.object(registry, "github", side_effect=[None, [], [], {"items": [{"title": title, "state": "closed"}]}]):
            self.assertEqual(registry.status("winget", "1.2.3"), "review-closed")
        with patch.object(registry, "github", side_effect=[None, [], [], {"items": []}]):
            self.assertEqual(registry.status("winget", "1.2.3"), "missing")
        with patch.object(registry, "github", side_effect=[None, [], refs, []]):
            with self.assertRaises(RuntimeError):
                registry.status("winget", "1.2.3")
        with patch.object(registry, "github", side_effect=[None, [], [], {"items": [], "incomplete_results": True}]):
            with self.assertRaises(RuntimeError):
                registry.status("winget", "1.2.3")

    def test_published_metadata_and_site(self):
        revision = "abcdef012345" + "0"*28
        tag = "rtx4090-v1.2.3"
        assets = []
        manifest = {"version":"1.2.3","tag":tag,"variants":{}}
        def asset(name):
            a = {"name":name,"size":123,"digest":"sha256:"+"a"*64,"state":"uploaded"}
            assets.append(a)
            return a
        for system in ("windows", "linux"):
            for cuda in g.CUDA:
                root = f"ninfer-{system}-x64-cuda{cuda}-sm89-{revision[:12]}"
                asset("SHA256SUMS-"+root+".txt")
                native = asset(root+(".7z.001" if system=="windows" else ".tar.gz.001"))
                a = asset(root+".zip") if system=="windows" else native
                manifest["variants"][system+"-"+cuda]={"root":root,"parts":[g.part(tag,a["name"],a["size"],"a"*64)]}
        for name in ("release.json","ninfer-rtx4090.json","ninfer-rtx4090-cuda13.json"):
            asset(name)
        release = {"tag_name":tag,"draft":False,"prerelease":False,"assets":assets}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            meta=root/"metadata.json";meta.write_text(json.dumps(manifest))
            with patch.object(g,"download",return_value=meta):
                g.from_published(tag,release,revision,root/"out")
                self.assertEqual(json.loads((root/"out/release.json").read_text()),manifest)
                manifest["variants"]["windows-12.9"]["parts"][0]["size"]=999
                meta.write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):
                    g.from_published(tag,release,revision,root/"bad")
            page=root/"index.html"
            page.write_text('<section id="package-managers"><code>ghcr.io/spk-c/ninfer-all-rtx4090:v0.1.10-cuda13.4</code><p>Docker command uses v0.1.10 as an example.</p></section><section id="release-downloads">Historical v0.1.10</section>')
            site.update(page,[release])
            updated=page.read_text()
            self.assertIn("v1.2.3-cuda13.4",updated)
            self.assertIn("Docker command uses v1.2.3",updated)
            self.assertIn("Historical v0.1.10",updated)
            site.update(page,[release])
            self.assertEqual(page.read_text(),updated)


if __name__ == "__main__":
    unittest.main()
