"""Guard the trusted cleanup workflow and its closed-PR selection contract."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/cancel-superseded.yml"
SPEC = importlib.util.spec_from_file_location(
    "closed_pr_cleanup", ROOT / ".github/scripts/cancel-closed-pr-runs.py")
CLOSED = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLOSED)


class CancelPRWorkflowTests(unittest.TestCase):
    def test_only_incomplete_pull_request_runs_are_selected(self):
        for status in CLOSED.ACTIVE:
            run = {"event": "pull_request", "status": status,
                   "pull_requests": [{"number": 7}]}
            self.assertTrue(CLOSED.obsolete(run, lambda _: {"state": "closed"}))
            self.assertFalse(CLOSED.obsolete(run, lambda _: {"state": "open"}))
            for event in ("push", "workflow_dispatch", "schedule", "pull_request_target"):
                self.assertFalse(CLOSED.obsolete(
                    dict(run, event=event), lambda _: self.fail("unrelated run queried")))
        for status in ("completed", "unknown", None):
            self.assertFalse(CLOSED.obsolete(
                {"event": "pull_request", "status": status},
                lambda _: self.fail("inactive run queried")))

    def test_only_trusted_master_checkout_and_no_broad_branch_cancellation(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        cancel = text.split("  cancel:", 1)[1]
        self.assertIn("github.repository == 'spk-c/ninfer-all-rtx4090'", cancel)
        self.assertIn("github.ref == 'refs/heads/master'", cancel)
        self.assertIn("persist-credentials: false", cancel)
        self.assertNotIn("pull_request.head", cancel)
        self.assertNotIn("ref:", cancel)
        self.assertIn("run: python3.11 .github/scripts/cancel-closed-pr-runs.py", cancel)
        self.assertNotIn("gh run cancel", cancel)
        self.assertNotIn("pull_request_target:", text)
        run = {"event": "pull_request", "status": "in_progress",
               "pull_requests": [], "head_branch": "dev/a", "head_sha": "abc",
               "head_repository": {"owner": {"login": "fork"}, "full_name": "fork/repo"}}
        wrong_head = {"state": "closed", "head": {
            "sha": "different", "ref": "dev/a", "repo": {"full_name": "fork/repo"}}}
        self.assertFalse(CLOSED.obsolete(run, lambda *a, **k: [wrong_head]))


if __name__ == "__main__":
    unittest.main()
