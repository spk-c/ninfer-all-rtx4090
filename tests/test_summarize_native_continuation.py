"""Offline recovery accounting; never turn interrupted evidence into a pass."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from summarize_native_continuation import console_records,combine

INV=[{"name":"ninfer_a"},{"name":"ninfer_b"},{"name":"ninfer_c"},{"name":"ninfer_d"}]
ORIGINAL=""" 1/4 Test #1: ninfer_a .... Passed 1.00 sec
 2/4 Test #2: ninfer_b ....***Skipped 0.06 sec
 3/4 Test #3: ninfer_c ....***Timeout 300.25 sec
        Start 4: ninfer_d
"""
RETRY=""" 1/2 Test #3: ninfer_c .... Passed 445.19 sec
 2/2 Test #4: ninfer_d .... Passed 2.00 sec
"""


def test_preserve_timeout_and_skip():
    old=console_records(ORIGINAL,INV)
    new=console_records(RETRY,INV,["ninfer_c","ninfer_d"])
    s=combine(INV,old,new,junit_complete=True,continuation_verified=True)
    assert s["passed"]==3 and s["skipped"]==1
    assert s["timeouts"]==0 and s["historical_timeouts"]==1
    assert s["functional_pass"]
    assert s["tests"][2]["history"][0]["status"]=="timeout"
    assert not s["original_junit_available"] and not s["release_approved"]


def test_partial_is_not_complete():
    old=console_records(ORIGINAL,INV)
    new=console_records(RETRY.splitlines()[0],INV,["ninfer_c","ninfer_d"])
    s=combine(INV,old,new)
    assert s["passed"]==2 and s["missing"]==1
    assert not s["coverage_complete"] and not s["functional_pass"]


def test_complete_console_is_not_final_verdict():
    old=console_records(ORIGINAL,INV)
    new=console_records(RETRY,INV,["ninfer_c","ninfer_d"])
    assert not combine(INV,old,new)["functional_pass"]
    assert not combine(INV,old,new,junit_complete=True)["functional_pass"]


@pytest.mark.parametrize("line",[
    ORIGINAL.replace("1/4","1/3",1),
    ORIGINAL.replace("#2: ninfer_b","#3: ninfer_b"),
    ORIGINAL.replace("ninfer_a","ninfer_wrong"),
    ORIGINAL.replace("Passed","***Exception"),
    ORIGINAL.replace("2/4","3/4"),
])
def test_bad_console_records_rejected(line):
    with pytest.raises(ValueError):
        console_records(line,INV)


def test_wrong_retry_rejected():
    old=console_records(ORIGINAL,INV)
    with pytest.raises(ValueError,match="unexpected"):
        combine(INV,old,[old[0]])
