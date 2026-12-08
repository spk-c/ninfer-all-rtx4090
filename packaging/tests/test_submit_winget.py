import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import jsonschema
import yaml

SPEC = importlib.util.spec_from_file_location(
    "submit_winget", Path(__file__).resolve().parents[1] / "submit_winget.py"
)
submit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(submit)


class SubmitWinGetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.installer = submit.IDENTIFIER + ".installer.yaml"
        self.url = "https://example.com/ninfer.zip"
        self.release = {"assets": [{"browser_download_url": self.url, "digest": "sha256:" + "a" * 64}]}

    def render(self, release_date):
        for suffix, kind in (("", "version"), (".locale.en-US", "defaultLocale"), (".installer", "installer")):
            data = {
                "PackageIdentifier": submit.IDENTIFIER,
                "PackageVersion": "0.1.20",
                "ManifestType": kind,
            }
            if kind == "installer":
                data["Installers"] = [{"InstallerUrl": self.url, "InstallerSha256": "A" * 64}]
            raw = yaml.safe_dump(data)
            if kind == "installer" and release_date is not None:
                raw += f"ReleaseDate: {release_date}\n"
            (self.folder / (submit.IDENTIFIER + suffix + ".yaml")).write_text(raw, encoding="utf-8")

        def fetch_schema(url, timeout):
            # The WinGet installer schema permits string or null at this field.
            schema = {"type": "object", "properties": {"ReleaseDate": {"type": ["string", "null"]}}}
            return io.StringIO(json.dumps(schema if ".installer." in url else {}))

        with patch.object(submit.urllib.request, "urlopen", side_effect=fetch_schema):
            result = submit.manifests(self.folder, "0.1.20", self.release)
        self.assertEqual(len(result), 3)
        return yaml.safe_load(result[self.installer])

    def test_plain_release_date_survives_schema_validation_and_yaml_roundtrip(self):
        self.assertEqual(self.render("2026-12-08")["ReleaseDate"], "2026-12-08")

    def test_other_valid_forms_unchanged(self):
        self.assertEqual(self.render("'2026-12-08'")["ReleaseDate"], "2026-12-08")
        self.assertIsNone(self.render("null")["ReleaseDate"])
        self.assertNotIn("ReleaseDate", self.render(None))

    def test_invalid_types_still_rejected(self):
        for value in ("75", "2026-12-08T03:02:01Z"):
            with self.subTest(value=value), self.assertRaises(jsonschema.ValidationError):
                self.render(value)

    def test_archive_digest_still_checked(self):
        self.release["assets"][0]["digest"] = "sha256:" + "b" * 64
        with self.assertRaisesRegex(ValueError, "Installer SHA-256 mismatch"):
            self.render("2026-12-08")
