import csv
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from attention_envelope_screen import CAPACITY, CONTEXTS, WIDTHS, read_arm, compare


def fixture(broad=False):
    return [dict(entry="append", geometry="d256-h24-kv4", kv_dtype="rk8v4",
                 mapping="fragmented", execution="graph", cache=cache, gate="off",
                 B=1, W=w, row_contexts=c, valid_columns=str(w), table_rows="0",
                 graph_calls=1, table_capacity=CAPACITY,
                 envelope_min=1 if broad else c+w, envelope_max=CAPACITY if broad else c+w,
                 median_us=100 if broad else 90, graph_nodes=2, output_hash="abc123",
                 workspace_bytes=4096, workspace_peak_bytes=2048, route_family=0)
            for w in WIDTHS for c in CONTEXTS for cache in ("cold","warm")]


def save(path, rows):
    with path.open("w", newline="") as f:
        writer=csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def test_matched_envelopes(tmp_path):
    a,b=tmp_path/"a.csv",tmp_path/"b.csv"
    save(a,fixture());save(b,fixture(True))
    result=compare(read_arm(a,"rk8v4",False),read_arm(b,"rk8v4",True))
    assert len(result)==30
    assert all(r["same_output_hash"] and r["same_route_family"] for r in result)
    assert all(r["exact_change_pct"] == pytest.approx(-10) for r in result)


@pytest.mark.parametrize("key,value", [("table_capacity",64),("envelope_max",42),
    ("median_us","nan"),("output_hash","0"),("route_family",9),("workspace_peak_bytes",5000)])
def test_bad_row(tmp_path,key,value):
    rows=fixture()
    rows[0][key]=value
    path=tmp_path/"bad.csv"
    save(path,rows)
    with pytest.raises(ValueError):
        read_arm(path,"rk8v4",False)


def test_incomplete_coverage(tmp_path):
    path=tmp_path/"bad.csv"
    save(path,fixture()[:-1])
    with pytest.raises(ValueError,match="coverage"):
        read_arm(path,"rk8v4",False)
