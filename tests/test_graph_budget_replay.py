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


def test_full_host_cache_ram_guard():
    import pytest
    from graph_budget_replay import require_host_headroom
    require_host_headroom(28672, 24576)
    with pytest.raises(RuntimeError, match="host RAM below"):
        require_host_headroom(28671, 24576)


def test_branch_candidate_headroom_override():
    from graph_budget_replay import replay_arguments
    base = ["model.ninfer", "--host","127.0.0.1","--port","8080",
            "--spec","dflash2","--max-context","196608","--kv-capacity","auto",
            "--kv-headroom-mib","1024","--host-cache-mib","24576",
            "--request-log-jsonl","production.jsonl"]
    kw = dict(port=18189, journal="isolated.jsonl", host_mib=24576,
              candidate_headroom=1664)
    a = replay_arguments(base, allowance=0, **kw)
    b = replay_arguments(base, allowance=512, **kw)
    assert a[a.index("--kv-headroom-mib")+1] == "1024"
    assert b[b.index("--kv-headroom-mib")+1] == "1664"
    assert b[b.index("--kv-capacity")+1] == "auto"
    assert base[base.index("--kv-headroom-mib")+1] == "1024"


def test_fixed_eight_gib_cache_requires_twelve_gib_available():
    import pytest
    from graph_budget_replay import require_host_headroom
    require_host_headroom(12288, 8192)
    with pytest.raises(RuntimeError, match="host RAM below"):
        require_host_headroom(12287, 8192)
