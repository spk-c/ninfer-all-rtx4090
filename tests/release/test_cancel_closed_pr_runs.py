"""Closed-PR cleanup must never cancel manual or tagged release jobs."""
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location("closed", Path(__file__).resolve().parents[2] / ".github/scripts/cancel-closed-pr-runs.py")
CLOSED = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLOSED)


class ClosedPRTests(unittest.TestCase):
    def setUp(self):
        self.run = dict(event="pull_request", status="in_progress",
                        pull_requests=[{"number": 7}])

    def test_explicit_closed_pr(self):
        self.assertTrue(CLOSED.obsolete(self.run, lambda _: {"state": "closed"}))
        self.assertFalse(CLOSED.obsolete(self.run, lambda _: {"state": "open"}))

    def test_manual_push_and_completed_are_never_cancelled(self):
        for event in ("workflow_dispatch", "push", "pull_request_target"):
            self.assertFalse(CLOSED.obsolete(self.run | {"event": event}, lambda _: self.fail("API called")))
        self.assertFalse(CLOSED.obsolete(self.run | {"status": "completed"}, lambda _: self.fail("API called")))

    def test_multiple_associations_require_all_closed(self):
        run = self.run | {"pull_requests": [{"number": 7}, {"number": 8}]}
        self.assertFalse(CLOSED.obsolete(run, lambda p: {"state": "open" if p.endswith("8") else "closed"}))

    def test_fallback_requires_matching_repo_branch_sha_and_no_open_pr(self):
        run = self.run | {"pull_requests": [], "head_branch": "dev/a",
                          "head_sha": "abc", "head_repository": {"owner": {"login": "fork"}, "full_name": "fork/repo"}}
        closed = {"state": "closed", "head": {"sha": "abc", "ref": "dev/a", "repo": {"full_name": "fork/repo"}}}
        self.assertTrue(CLOSED.obsolete(run, lambda *a, **k: [closed]))
        self.assertFalse(CLOSED.obsolete(run, lambda *a, **k: [closed, {"state": "open"}]))
        self.assertFalse(CLOSED.obsolete(run | {"head_sha": "other"}, lambda *a, **k: [closed]))
        self.assertFalse(CLOSED.obsolete(run, lambda *a, **k: []))
        self.assertFalse(CLOSED.obsolete(run | {"head_repository": None}, lambda *a, **k: self.fail("API called")))


if __name__ == "__main__":
    unittest.main()
