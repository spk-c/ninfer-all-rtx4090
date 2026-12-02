from pathlib import Path
import copy
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from roadmap_build_replay import qualify, board_min


def arm():
    return {"engine_comparison":{"max_context":196608}, "settings":{"prefill_a8":True},
            "replay_status":0,"metrics_status":0,"correct_tasks":3,"tasks":3,
            "requests":16,"completed_requests":16,
            "by_task":{"read":10,"mixed":20,"long":70},"wall_s":100,
            "sums":{"completion_tokens":3237},"minimum_board_free_mib":1024,
            "fatal_diagnostics":[]}


def test_matched_pair():
    a,b=arm(),arm()
    b["wall_s"]=99
    result=qualify(a,b)
    assert result["screen_pass"] and result["matched_work"]
    assert result["wall_change_pct"]==pytest.approx(-1)


@pytest.mark.parametrize("key,value",[
    ("wall_s",103),("settings",{"prefill_a8":False}),
    ("engine_comparison",{}),("correct_tasks",2),
    ("sums",{"completion_tokens":3238}),("minimum_board_free_mib",767),
    ("fatal_diagnostics",["cuda error"]),("completed_requests",15)])
def test_reject(key,value):
    a,b=arm(),arm()
    b[key]=value
    assert not qualify(a,b)["screen_pass"]


def test_board_min(tmp_path):
    p=tmp_path/"gpu.csv"
    p.write_text("timestamp, memory.free [MiB]\n1, 1500 MiB\n2, 900 MiB\n")
    assert board_min(p)==900
    p.write_text("timestamp,memory.free [MiB]\n1,nan MiB\n")
    with pytest.raises(ValueError):
        board_min(p)
