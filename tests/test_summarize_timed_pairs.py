"""Do not promote partial, confounded or regressing timed replay evidence."""
from pathlib import Path
import copy
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from summarize_timed_pairs import summarize


def pair(rep=0,control=200,candidate=212,wall=-5.0):
    config={"rep":rep,"sha256":{"control":"a","candidate":"b"},
            "launcher_sha256":"launcher","reference_sha256":"reference",
            "duration_seconds":900,"host_mib":8192,"physical_kv":196608,
            "task_order":["read","mixed","long"],"board_floor_mib":768,
            "experimental_flags":"off","prefill_align":True,"repeated_fixture":True,
            "order":["control","candidate"] if rep%2==0 else ["candidate","control"],
            "seed":42+(rep+1)*10000}
    def arm(n):
        return {"settings":{"vision":True},"engine_comparison":{"kv":196608},
                "full_window":True,"duration_seconds":900,"correct_total":n,
                "started_tasks":n,"requests":n*5,"completed_requests":n*5,
                "replay_status":0,"metrics_status":0,"fatal_diagnostics":[],
                "minimum_board_free_mib":1500,"completed_within_window":n}
    verdict={"rep":rep,"functional_pass":True,"control_tasks":control,
             "candidate_tasks":candidate,"arms":{"control":arm(control),"candidate":arm(candidate)}}
    work={"observable_common_work_match":True,"common_request_wall_change_pct":wall,
          "matched_request_seeds":1000}
    return config,verdict,work


def test_partial_is_not_qualification():
    a=pair()
    b=pair(1)
    result=summarize([a,(b[0],None,None)])
    assert result["functional_pairs"]==1
    assert result["pending_or_missing_pairs"]==2
    assert not result["functional_gate"]
    assert not result["five_percent_throughput_target_met"]


def test_three_pairs_target():
    result=summarize([pair(i) for i in range(3)])
    assert result["functional_gate"]
    assert result["no_common_work_regression_gate"]
    assert result["five_percent_throughput_target_met"]
    assert not result["token_identity_proven"] and not result["release_approved"]


def test_repeated_regression_not_hidden():
    result=summarize([pair(),pair(1,wall=2.1),pair(2)])
    assert result["functional_gate"]
    assert not result["no_common_work_regression_gate"]
    assert not result["five_percent_throughput_target_met"]


def test_matched_but_below_target():
    result=summarize([pair(i,candidate=202,wall=-1.0) for i in range(3)])
    assert result["no_common_work_regression_gate"]
    assert not result["five_percent_throughput_target_met"]


def test_failed_and_unfinished_recorded():
    a,b,c=pair(),pair(1),pair(2)
    result=summarize([a,(b[0],{"rep":1,"error":"failed"},None),
                      (c[0],{"rep":2,"arms":{}},None)])
    assert result["failed_pairs"]==1 and result["pending_or_missing_pairs"]==1


def test_unmatched_work_not_pass():
    a,b,c=pair(),pair(1),pair(2)
    b[2]["observable_common_work_match"]=False
    result=summarize([a,b,c])
    assert result["functional_gate"] and result["matched_observable_work_pairs"]==2
    assert not result["no_common_work_regression_gate"]


@pytest.mark.parametrize("kind",["binary","order","seed","duplicate","duration","arm","count","reserve","nan"])
def test_confounded_rejected(kind):
    a,b=pair(),pair(1)
    if kind=="binary":b[0]["sha256"]["candidate"]="other"
    if kind=="order":b[0]["order"].reverse()
    if kind=="seed":b[0]["seed"]=42
    if kind=="duplicate":b=copy.deepcopy(a)
    if kind=="duration":b[0]["duration_seconds"]=899
    if kind=="arm":b[1]["arms"]["candidate"]["settings"]={}
    if kind=="count":b[1]["candidate_tasks"]=9
    if kind=="reserve":b[1]["arms"]["candidate"]["minimum_board_free_mib"]=767
    if kind=="nan":b[2]["common_request_wall_change_pct"]=float("nan")
    with pytest.raises(ValueError):
        summarize([a,b])
