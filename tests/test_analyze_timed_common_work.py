"""Keep observed work equality separate from raw hash equality."""
import copy
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from analyze_timed_common_work import compare, WORK_FIELDS


def arm(n=2):
    tasks=[]
    requests=[]
    for i in range(n):
        seed=42+31*i
        task=("read","mixed","long")[i%3]
        tasks.append({"task":task,"seed":seed,"correct":True,
                      "expressions":{"batches":"items // size"},"reads":["batches.py"],
                      "tested":[],"tool_events":[]})
        row={f:1 for f in WORK_FIELDS}
        row.update(seed=seed,status="ok",server_event="request_done",
                   tag="review",cls=task,input_sha256="in",output_sha256="out",
                   usage={"prompt_tokens":12,"completion_tokens":1},
                   finish="stop",wall_s=1.0)
        requests.append(row)
    return {"task_scores":tasks,"request_rows":requests,
            "requests":len(requests),"completed_requests":len(requests)}


def test_extra_tasks_and_random_ids():
    a,b=arm(),arm(3)
    b["request_rows"][0]["input_sha256"]="different"
    b["request_rows"][0]["output_sha256"]="different"
    b["request_rows"][1]["wall_s"]=0.9
    r=compare(a,b)
    assert r["common_started_tasks"]==r["matching_task_scores_and_tools"]==2
    assert r["matched_request_seeds"]==2
    assert r["observable_common_work_match"]
    assert not r["exact_raw_request_hashes"] and not r["token_identity_proven"]
    assert r["common_request_wall_change_pct"]==pytest.approx(-5)
    assert r["common_counter_totals"]["completion_tokens"]=={"control":2,"candidate":2}


def test_work_mismatch_not_hidden_by_equal_total():
    a,b=arm(),arm()
    b["request_rows"][0]["completion_tokens"]=2
    b["request_rows"][1]["completion_tokens"]=0
    r=compare(a,b)
    assert r["matched_request_seeds"]==2
    assert not r["observable_common_work_match"]
    assert r["common_counter_totals"]["completion_tokens"]=={"control":2,"candidate":2}
    assert r["matching_fields"]["all_work_fields"]==0


def test_action_difference():
    a,b=arm(),arm()
    b["task_scores"][0]["tool_events"]=[{"name":"read_file"}]
    assert not compare(a,b)["observable_common_work_match"]


def test_request_schedule_difference():
    a,b=arm(),arm()
    b["request_rows"][0]["seed"]+=1
    r=compare(a,b)
    assert r["schedule_mismatches"]==[42]
    assert not r["observable_common_work_match"]


@pytest.mark.parametrize("kind",["duplicate","missing","failed","stage","task","counter","hash","wall"])
def test_invalid_evidence(kind):
    a,b=arm(),arm()
    row=b["request_rows"][0]
    if kind=="duplicate":b["request_rows"][1]["seed"]=42
    if kind=="missing":b["requests"]=3
    if kind=="failed":row["server_event"]="request_error"
    if kind=="stage":row["tag"]="other"
    if kind=="task":b["task_scores"][0]["task"]="long"
    if kind=="counter":row["accepted_tokens"]=-1
    if kind=="hash":row["output_sha256"]=""
    if kind=="wall":row["wall_s"]=float("nan")
    with pytest.raises(ValueError):
        compare(a,b)


def test_phase_totals_preserve_cold_and_warm_separately():
    from analyze_timed_common_work import PHASES
    a,b=arm(4),arm(4)
    for x in a["request_rows"]:
        x["server_timings_s"]={p:1.0 for p in PHASES}
    for x in b["request_rows"]:
        x["server_timings_s"]={p:0.9 for p in PHASES}
    result=compare(a,b)["server_phase_totals"]
    assert result["all"]["requests"]==4
    assert result["first_cycle"]["requests"]==3
    assert result["repeated_cycles"]["requests"]==1
    assert result["all"]["phases"]["decode"]["change_pct"]==pytest.approx(-10)
    del b["request_rows"][0]["server_timings_s"]["decode"]
    with pytest.raises(ValueError,match="server timing"):
        compare(a,b)
