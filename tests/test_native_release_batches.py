"""Offline coverage checks for serial native qualification batches."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from native_release_batches import plan_batches, summarize

TESTS=[{"name":n} for n in ("a","b","c","d")]
PREVIOUS={"coverage_complete":True,"functional_pass":True,"tests":[
    {"test":n,"status":s,"history":[{"time_s":t}]} for n,s,t in
    (("a","passed",600),("b","passed",500),("c","skipped",0),("d","passed",300))]}

def test_batches_cover_inventory_in_order():
    groups=plan_batches(TESTS,PREVIOUS)
    assert [g["tests"] for g in groups]==[["a"],["b","c","d"]]
    assert [g["estimated_s"] for g in groups]==[600,801]

def test_reject_incomplete_history():
    with pytest.raises(ValueError):
        plan_batches(TESTS,dict(PREVIOUS,coverage_complete=False))
    with pytest.raises(ValueError):
        plan_batches(TESTS[:-1],PREVIOUS)

def test_full_coverage_and_skips():
    rows=[{"test":r["test"],"status":r["status"]} for r in PREVIOUS["tests"]]
    assert summarize(TESTS,PREVIOUS,[rows[:2],rows[2:]])["functional_pass"]
    assert not summarize(TESTS,PREVIOUS,[rows[:2]])["functional_pass"]
    rows[0]["status"]="skipped"
    s=summarize(TESTS,PREVIOUS,[rows])
    assert not s["functional_pass"] and s["new_skips"]==["a"]
    rows[0]["status"]="failed"
    assert summarize(TESTS,PREVIOUS,[rows])["failed"]==1

def test_duplicate_batch_result_rejected():
    with pytest.raises(ValueError):
        summarize(TESTS,PREVIOUS,[[{"test":"a","status":"passed"}]]*2)


def test_ctest_paths_are_absolute_even_for_relative_output(tmp_path,monkeypatch):
    from native_release_batches import ctest_command
    monkeypatch.chdir(tmp_path)
    cmd=ctest_command(Path("build"),Path("results/selection.txt"),Path("results/ctest.xml"))
    for flag,relative in (("--test-dir","build"),
                          ("--tests-from-file","results/selection.txt"),
                          ("--output-junit","results/ctest.xml")):
        path=Path(cmd[cmd.index(flag)+1])
        assert path.is_absolute()
        assert path==tmp_path/relative
