from pathlib import Path
import copy
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from graph_budget_replay import compare


def arm():
    return {"pass": True, "engine": {"max_context": 196608, "kv_cache": "rk8v4"},
            "near_limit": [{"branch": b, "seed": i, "output_sha256": str(i), "wall_s": 1.0}
                           for i, b in enumerate(("A", "B", "A-return"))],
            "startup": {"kv_capacity": 227008}, "coding": {"wall_s": 100.0}}


def test_matched_outputs_and_capacity_tradeoff():
    a, b = arm(), arm()
    b["startup"]["kv_capacity"] = 245056
    b["coding"]["wall_s"] = 101.0
    result = compare(a, b)
    assert result["qualified"]
    assert result["physical_kv_delta"] == 18048
    assert abs(result["coding_wall_change_pct"] - 1) < 1e-8


def test_reject_incomplete_or_misaligned_branches():
    a = arm()
    for change in ("missing", "extra", "seed", "hash", "engine", "failed"):
        b = copy.deepcopy(a)
        if change == "missing":
            b["near_limit"].pop()
        elif change == "extra":
            b["near_limit"].append(b["near_limit"][0])
        elif change == "seed":
            b["near_limit"][0]["seed"] = -1
        elif change == "hash":
            b["near_limit"][0]["output_sha256"] = "different"
        elif change == "engine":
            b["engine"]["kv_cache"] = "rk4v4"
        else:
            b["pass"] = False
        assert not compare(a, b)["qualified"]
