from pathlib import Path
import copy
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from fused_copy_replay import qualify, routes


def arm():
    return {"engine_comparison": {"kv_capacity": 196608},
            "replay_status": 0, "metrics_status": 0, "correct_tasks": 3,
            "tasks": 3, "requests": 15, "completed_requests": 15, "wall_s": 100,
            "by_task": {"read": 1, "mixed": 2, "long": 97},
            "sums": {"completion_tokens": 123}, "fatal_diagnostics": [],
            "routes": {"direct/64/page": 2}}


def test_trace_route_parser():
    assert routes("ignored\n[kv-copy] fused planes=64 order=page\n"
                  "[kv-copy] direct planes=4 order=head\n"
                  "[kv-copy] fused planes=64 order=page\n") == {
                      "fused/64/page": 2, "direct/4/head": 1}


def test_require_actual_route_coverage_and_matching_counts():
    a = arm()
    b = copy.deepcopy(a)
    b["routes"] = {"fused/64/page": 2}
    assert qualify(a, b, True)["route_coverage"]
    assert not qualify(a, a, True)["route_coverage"]
    assert qualify(b, b, True)["qualification_failed"]
    b["routes"]["fused/64/page"] = 1
    assert qualify(a, b, True)["qualification_failed"]


def test_reject_workload_and_failure_mismatch():
    a = arm()
    for changes in ({"sums": {"completion_tokens": 124}},
                    {"fatal_diagnostics": ["cuda_error"]},
                    {"correct_tasks": 2}, {"requests": 16}):
        assert qualify(a, a | changes)["qualification_failed"]
    assert qualify(a, a)["wall_change_pct"] == 0
