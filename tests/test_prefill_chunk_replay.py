from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from prefill_chunk_replay import with_chunk, compare, board_free


def arm(chunk=4096):
    return {"engine_comparison": {"kv_capacity": 196608, "prefill_chunk": chunk},
            "replay_status": 0, "metrics_status": 0, "correct_tasks": 3,
            "tasks": 3, "requests": 15, "completed_requests": 15, "wall_s": 100,
            "by_task": {"read": 1, "mixed": 2, "long": 97},
            "sums": {"completion_tokens": 123}, "fatal_diagnostics": [],
            "min_board_free_mib": 1000, "startup_free_mib": 1500, "workspace_mib": 900}


def test_chunk_only_changes_copy_of_launcher():
    cfg = {"Arguments": ["model.ninfer", "--prefill-chunk", "4096", "--port", "18189"]}
    assert with_chunk(cfg, 8192)["Arguments"][2] == "8192"
    assert cfg["Arguments"][2] == "4096"
    with pytest.raises(ValueError):
        with_chunk(cfg, 123)


def test_comparison_excludes_only_chunk_and_distinguishes_work_and_reserve():
    a, b = arm(), arm(8192)
    result = compare(a, b, 8192)
    assert result["matched_work"] and result["reserve_pass"]
    assert result["wall_change_pct"] == 0
    assert compare(a, b, 2048)["configuration_mismatch"]
    assert compare(a, b | {"engine_comparison": {"kv_capacity": 196544,
        "prefill_chunk": 8192}}, 8192)["configuration_mismatch"]
    assert not compare(a, b | {"sums": {}}, 8192)["matched_work"]
    assert not compare(a, b | {"min_board_free_mib": 767}, 8192)["reserve_pass"]
    assert compare(a, b | {"fatal_diagnostics": ["cuda_error"]}, 8192)["qualification_failed"]


def test_board_free_missing_and_numeric(tmp_path):
    p = tmp_path / "gpu.csv"
    p.write_text("timestamp, memory.free [MiB]\na, 999 MiB\nb, N/A\nc, 800 MiB\n")
    assert board_free(p) == 800
    p.write_text("timestamp, memory.used [MiB]\na, 900 MiB\n")
    assert board_free(p) is None
