from pathlib import Path
import sqlite3
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from profile_prefill_pair import union, overlap, duration, summarize


def test_union_and_overlap():
    a=union([(0,5),(3,7),(9,12),(12,15),(16,16)])
    assert a==[(0,7),(9,15)]
    assert overlap(a,[(2,10),(13,20)])==[(2,7),(9,10),(13,15)]
    assert duration(overlap(a,[(2,10),(13,20)]))==8
    with pytest.raises(ValueError):
        union([(4,3)])


def fixture(path,missing=False):
    with sqlite3.connect(path) as db:
        db.executescript("""
        CREATE TABLE StringIds(id INTEGER,value TEXT);
        INSERT INTO StringIds VALUES(1,'matmul'),(2,'decode'),(3,'prefill');
        CREATE TABLE NVTX_EVENTS(text TEXT,textId INTEGER,start INTEGER,end INTEGER);
        INSERT INTO NVTX_EVENTS VALUES('bench.measured/pp',NULL,0,100000000);
        INSERT INTO NVTX_EVENTS VALUES(NULL,3,10000000,60000000);
        CREATE TABLE CUPTI_ACTIVITY_KIND_KERNEL(start INTEGER,end INTEGER,demangledName INTEGER);
        INSERT INTO CUPTI_ACTIVITY_KIND_KERNEL VALUES
            (0,15000000,1),(20000000,50000000,1),(30000000,55000000,1),
            (65000000,85000000,2),(100000000,120000000,2);
        CREATE TABLE CUPTI_ACTIVITY_KIND_MEMCPY(start INTEGER,end INTEGER);
        INSERT INTO CUPTI_ACTIVITY_KIND_MEMCPY VALUES(15000000,20000000);
        """)
        if not missing:
            db.execute("INSERT INTO NVTX_EVENTS VALUES(NULL,2,60000000,90000000)")


def test_phase_clips_and_distinguishes_sum_union(tmp_path):
    p=tmp_path/"trace.sqlite"
    fixture(p)
    result=summarize(p)
    prefill=result["prefill"]
    assert prefill["wall_ms"]==50
    assert prefill["kernel_union_ms"]==40
    assert prefill["kernel_sum_ms"]==60
    assert prefill["activity_union_ms"]==45
    assert prefill["gpu_idle_ms"]==5
    assert prefill["top_kernels"]==[{"name":"matmul","sum_ms":60,"calls":3}]
    assert result["decode"]["kernel_sum_ms"]==20
    assert result["measured"]["kernel_union_ms"]==70


def test_missing_phase_refused(tmp_path):
    p=tmp_path/"trace.sqlite"
    fixture(p,missing=True)
    with pytest.raises(ValueError,match="missing phase"):
        summarize(p)
