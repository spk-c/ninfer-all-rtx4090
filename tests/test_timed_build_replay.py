"""Timed replay accounting, not an assertion of model throughput."""
import copy
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from timed_build_replay import window_score, qualify

NS=10**9


def fixture():
    window={"start_ns":NS,"deadline_ns":11*NS,"end_ns":13*NS,"duration_seconds":10}
    scores=[{"task":"read","seed":42,"correct":True,"sent_ns":NS,"done_ns":2*NS,
             "wall_s":1,"within_window":True},
            {"task":"mixed","seed":73,"correct":True,"sent_ns":2*NS,"done_ns":13*NS,
             "wall_s":11,"within_window":False}]
    metrics={"task_scores":scores,"correct_tasks":2,"requests":2,"completed_requests":2,
             "request_rows":[{"seed":i,"status":"ok","input_sha256":"a","output_sha256":"b"}
                             for i in (42,73)]}
    return metrics,window


def test_window_counts_only_completed_tasks():
    m,w=fixture()
    r=window_score(m,w,10,42)
    assert r["full_window"]
    assert r["completed_within_window"]==1 and r["correct_total"]==2
    assert r["elapsed_s"]==12
    assert r["finished"][0]["requests"]==[[42,"a","b"]]


@pytest.mark.parametrize("kind",["seed","order","timestamp","classification","hash","duplicate"])
def test_invalid_evidence(kind):
    m,w=fixture()
    if kind=="seed":m["task_scores"][0]["seed"]=41
    if kind=="order":m["task_scores"][0]["task"]="long"
    if kind=="timestamp":m["task_scores"][1]["sent_ns"]=12*NS
    if kind=="classification":m["task_scores"][1]["within_window"]=True
    if kind=="hash":del m["request_rows"][0]["output_sha256"]
    if kind=="duplicate":m["request_rows"].append(m["request_rows"][0])
    with pytest.raises(ValueError):
        window_score(m,w,10,42)


def arm():
    r=window_score(*fixture(),10,42)
    return r|{"engine_comparison":{"max_context":196608},"settings":{"kv":"rk8v4"},
              "fatal_diagnostics":[],"minimum_board_free_mib":1024,
              "replay_status":0,"metrics_status":0}


def test_exact_work_and_function_are_separate():
    a,b=arm(),arm()
    assert qualify(a,b)["same_completed_work"]
    b["finished"][0]["requests"][0][2]="different"
    r=qualify(a,b)
    assert r["functional_pass"] and not r["same_completed_work"]
    assert r["exact_common_tasks"]==0


@pytest.mark.parametrize("key,value",[("full_window",False),("correct_total",1),
    ("completed_requests",1),("minimum_board_free_mib",767),("minimum_board_free_mib",float("nan")),
    ("fatal_diagnostics",["cuda error"]),("settings",{}),("replay_status",1)])
def test_bad_arm_rejected(key,value):
    a,b=arm(),arm()
    b[key]=value
    assert not qualify(a,b)["functional_pass"]
