import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import promote_container_tags as tags


class StableContainerTagsTests(unittest.TestCase):
    def test_numeric_version_order_and_exclusions(self):
        releases = [
            {"tag_name": "rtx4090-v0.1.9"},
            {"tag_name": "rtx4090-v0.1.10"},
            {"tag_name": "rtx4090-v0.1.11", "prerelease": True},
            {"tag_name": "rtx4090-v0.1.12", "draft": True},
            {"tag_name": "v99.0.0"},
        ]
        self.assertEqual(tags.latest_stable(releases), "rtx4090-v0.1.10")

    @patch.object(tags, "current_stable", return_value="rtx4090-v0.1.11")
    @patch.object(tags, "public_headers")
    def test_backfill_cannot_change_aliases(self, auth, stable):
        tags.promote("0.1.10")
        auth.assert_not_called()

    @patch.object(tags, "current_stable", return_value="rtx4090-v0.1.10")
    @patch.object(tags, "public_headers", return_value={})
    @patch.object(tags, "manifest_digest", side_effect=["sha256:a", None])
    @patch.object(tags.subprocess, "run")
    def test_requires_both_sources(self, run, digest, auth, stable):
        with self.assertRaises(RuntimeError):
            tags.promote("0.1.10")
        run.assert_not_called()

    @patch.object(tags, "current_stable", return_value="rtx4090-v0.1.10")
    @patch.object(tags, "public_headers", return_value={})
    @patch.object(tags.subprocess, "run")
    def test_alias_mapping_and_idempotency(self, run, auth, stable):
        digests = {"v0.1.10-cuda12.9": "sha256:a", "v0.1.10-cuda13.4": "sha256:b"}
        def create(args, check):
            alias = args[-2].rsplit(":", 1)[1]
            digests[alias] = args[-1].split("@")[1]
        run.side_effect = create
        with patch.object(tags, "manifest_digest", side_effect=lambda t, h: digests.get(t)):
            tags.promote("0.1.10")
            self.assertEqual(run.call_count, 3)
            self.assertEqual(digests["cuda12.9"], "sha256:a")
            self.assertEqual(digests["cuda13.4"], "sha256:b")
            self.assertEqual(digests["latest"], "sha256:b")
            tags.promote("0.1.10", check_only=True)
            tags.promote("0.1.10")
            self.assertEqual(run.call_count, 3)

    @patch.object(tags, "current_stable", side_effect=["rtx4090-v0.1.10", "rtx4090-v0.1.11"])
    @patch.object(tags, "public_headers", return_value={})
    @patch.object(tags, "manifest_digest", side_effect=["sha256:a", "sha256:b"])
    @patch.object(tags.subprocess, "run")
    def test_new_release_appearing_mid_run(self, run, digest, auth, stable):
        tags.promote("0.1.10")
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
