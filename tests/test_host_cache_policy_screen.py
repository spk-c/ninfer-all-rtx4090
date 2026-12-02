from pathlib import Path
import copy
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from host_cache_policy_screen import policy_args, screen


def arm(mib=8192):
    return {"pass": True, "engine": {"max_context": 196608, "kv_cache": "rk8v4"},
            "near_limit": [{"branch": b, "seed": i, "output_sha256": str(i),
                            "wall_s": 1.0, "computed_prefill_tokens": 10,
                            "prefix_cache_hit_tokens": 20}
                           for i, b in enumerate(("A", "B", "A-return"))],
            "startup": {"kv_capacity": 219328, "within_allowance": True},
            "coding": {"wall_s": 100.0, "sums": {"completion_tokens": 123}, "requests": 16},
            "host_available_checkpoints_mib": [15000] * 5,
            "minimum_board_free_mib": 900, "resolved_host_mib": mib}


def test_policies_only_differ_in_host_cache():
    a, b = policy_args("fixed8", 18189), policy_args("auto12", 18189)
    assert a.host_mib == 8192 and a.auto_host_cap_mib is None
    assert b.host_mib == b.auto_host_cap_mib == 12288
    assert a.candidate_headroom == b.candidate_headroom == 1664
    with pytest.raises(ValueError):
        policy_args("other", 18189)


def test_matched_safe_pair():
    result = screen(arm(), arm(12288))
    assert result["qualified"] and result["screen_pass"] and result["matched_work"]


@pytest.mark.parametrize("change", ["capacity", "work", "ram", "vram", "budget",
                                    "graph", "time", "coverage", "hash"])
def test_failed_screen(change):
    a, b = arm(), arm(12288)
    if change == "capacity":
        b["startup"]["kv_capacity"] -= 64
    elif change == "work":
        b["coding"]["sums"]["completion_tokens"] += 1
    elif change == "ram":
        b["host_available_checkpoints_mib"][-1] = 4095
    elif change == "vram":
        b["minimum_board_free_mib"] = 767
    elif change == "budget":
        b["resolved_host_mib"] = 12289
    elif change == "graph":
        b["startup"]["within_allowance"] = False
    elif change == "time":
        b["coding"]["wall_s"] = 103
    elif change == "coverage":
        b["host_available_checkpoints_mib"].pop()
    else:
        b["near_limit"][0]["output_sha256"] = "different"
    assert not screen(a, b)["screen_pass"]
