from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from adaptive_replay import ENGINE_KEYS, arm_arguments, compare_pair, engine_identity


BASE = [
    "model.ninfer", "--host", "127.0.0.1", "--port", "8080",
    "--spec", "dflash2", "--max-context", "196608", "--kv-capacity", "auto",
    "--host-cache-mib", "24576", "--request-log-jsonl", "production.jsonl",
    "--draft-tokens", "7",
]


def args_for(base=BASE, adaptive=False, capacity=196608):
    return arm_arguments(base, adaptive=adaptive, host_mib=8192,
                         kv_capacity=capacity, port=18189, journal="isolated.jsonl")


def test_pin_physical_capacity_and_preserve_fixed_launcher():
    fixed, adaptive = args_for(), args_for(adaptive=True)
    assert adaptive == fixed + ["--adaptive-mtp"]
    for flag, value in (("--kv-capacity", "196608"), ("--host-cache-mib", "8192"),
                        ("--port", "18189"), ("--request-log-jsonl", "isolated.jsonl")):
        assert fixed[fixed.index(flag) + 1] == value
    assert BASE[BASE.index("--kv-capacity") + 1] == "auto"
    assert "--adaptive-mtp" not in BASE


@pytest.mark.parametrize("base,capacity", [
    (BASE + ["--adaptive-mtp"], 196608),
    (BASE + ["--kv-capacity", "196608"], 196608),
    (BASE, 196607),
    (["0.0.0.0" if value == "127.0.0.1" else value for value in BASE], 196608),
])
def test_reject_confounded_launcher(base, capacity):
    with pytest.raises(ValueError):
        args_for(base, capacity=capacity)


def test_validate_effective_capacity_policy_and_host_budget():
    start = {"engine": dict.fromkeys(ENGINE_KEYS, 1),
             "memory": {"host_cache_budget_bytes": 8192 << 20}}
    start["engine"].update(kv_capacity=196608, mtp_policy="adaptive")
    params = {"adaptive": True, "host_mib": 8192, "kv_capacity": 196608}
    assert engine_identity(start, **params)["kv_capacity"] == 196608
    for changes in ({"kv_capacity": 207744}, {"host_mib": 24576}, {"adaptive": False}):
        with pytest.raises(ValueError):
            engine_identity(start, **(params | changes))


def successful_arm(wall=100):
    return {"engine_comparison": {"kv_capacity": 196608}, "replay_status": 0,
            "metrics_status": 0, "correct_tasks": 3, "tasks": 3, "requests": 15,
            "completed_requests": 15, "wall_s": wall,
            "by_task": {"read": 1, "mixed": 2, "long": wall - 3}}


def test_only_correct_matched_pairs_receive_performance_delta():
    control = successful_arm()
    candidate = successful_arm(90)
    assert compare_pair(control, candidate)["wall_change_pct"] == pytest.approx(-10)
    bad = candidate | {"engine_comparison": {"kv_capacity": 207744}}
    assert compare_pair(control, bad) == {"configuration_mismatch": True}
    for change in ({"correct_tasks": 2}, {"completed_requests": 14}, {"wall_s": 0},
                   {"replay_status": 1}, {"metrics_status": 1}, {"tasks": 0}):
        assert compare_pair(control, candidate | change) == {"qualification_failed": True}


def test_board_sample_summary_handles_missing_fields(tmp_path):
    from adaptive_replay import summarize_gpu

    path = tmp_path / "gpu.csv"
    path.write_text(
        "timestamp, temperature.gpu, power.draw [W], memory.used [MiB], utilization.gpu [%]\n"
        "a, 48.5, 120 W, 1234 MiB, 10 %\n"
        "b, 60.5, 300 W, 22000 MiB, 99 %\n"
        "c, N/A, N/A, 21000 MiB, 90 %\n",
        encoding="utf-8",
    )
    summary = summarize_gpu(path)
    assert summary["power_w"] == {"samples": 2, "median": 210, "peak": 300}
    assert summary["vram_mib"] == {"samples": 3, "median": 21000, "peak": 22000}
    assert summary["temperature_c"]["samples"] == 2


def test_explicit_capacity_removes_auto_headroom_from_both_arms():
    base = BASE + ["--kv-headroom-mib", "1024"]
    fixed = args_for(base)
    adaptive = args_for(base, adaptive=True)
    assert "--kv-headroom-mib" not in fixed
    assert adaptive == fixed + ["--adaptive-mtp"]
    assert base[-2:] == ["--kv-headroom-mib", "1024"]
    with pytest.raises(ValueError):
        args_for(BASE + ["--kv-headroom-mib"])
