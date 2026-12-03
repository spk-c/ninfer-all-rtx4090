import csv
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from prompt_warp_screen import CONTEXTS, WIDTH, CAPACITY, read_arm, compare


def fixture(path, warps=8):
    rows=[dict(entry="append",geometry="d256-h24-kv4",kv_dtype="rk8v4",
               execution="graph",cache="cold",mapping="fragmented",gate="off",B=1,
               W=WIDTH,table_capacity=CAPACITY,envelope_max=c+WIDTH,graph_calls=1,
               row_contexts=c,median_us=100,output_hash="123abc",graph_nodes=2,
               workspace_bytes=4096) for c in CONTEXTS]
    with path.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return "\n".join(f"[prompt-warp] width={WIDTH} keys={c+WIDTH} warps={warps} splits=1"
                     for c in CONTEXTS)


def test_matched(tmp_path):
    p=tmp_path/"arm.csv"
    a=read_arm(p,fixture(p),0)
    b=read_arm(p,fixture(p,4),4)
    c=read_arm(p,fixture(p),8)
    for r in b.values():
        r["median_us"]=90
    result=compare({"0":a,"4":b,"8":c})
    assert len(result)==5
    assert all(r["same_hash"] and r["w4_change_pct"]==pytest.approx(-10) for r in result)


def test_wrong_shape(tmp_path):
    p=tmp_path/"arm.csv"
    with pytest.raises(ValueError,match="unverified"):
        read_arm(p,fixture(p),4)


def test_missing_trace(tmp_path):
    p=tmp_path/"arm.csv"
    log=fixture(p)
    with pytest.raises(ValueError,match="unverified"):
        read_arm(p,"\n".join(log.splitlines()[:-1]),8)
