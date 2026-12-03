"""Coverage and identity checks for the focused cache trace reader."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools/bench"))
from compare_cache_frontier_trace import collect, compare


def fixture(root):
    states=[]
    kv=[]
    for occurrence,kind in enumerate(("chunk-3072","resume-3072")):
        for name,plane in (("gdn-0","conv"),("gdn-0","recurrent"),("state","hidden")):
            file=f"{occurrence}-{name}-{plane}.bin"
            (root/file).write_bytes(b"identical")
            states.append({"kind":f"{kind}-{name}","name":plane,"file":file,
                           "dtype":1,"shape":[1,1,1,1]})
        for plane in ("k","v","kscale","vscale"):
            file=f"{occurrence}-kv-{plane}.bin"
            (root/file).write_bytes(b"identical")
            kv.append({"kind":kind,"layer":0,"name":plane,"file":file,
                       "dtype":1,"leading":1,"frontier":3072,"heads":1})
    (root/"index.jsonl").write_text("\n".join(map(json.dumps,states)))
    (root/"kv.jsonl").write_text("\n".join(map(json.dumps,kv)))


def test_identical_and_different(tmp_path):
    fixture(tmp_path)
    result=compare(collect(tmp_path,3072,1,1))[0]
    assert result["gdn_differences"]==0 and not result["kv_differences"]
    (tmp_path/"1-gdn-0-recurrent.bin").write_bytes(b"changed")
    (tmp_path/"1-kv-v.bin").write_bytes(b"changed")
    (tmp_path/"1-state-hidden.bin").write_bytes(b"changed")
    result=compare(collect(tmp_path,3072,1,1))[0]
    assert result["gdn_differences"]==1 and result["hidden_differs"]
    assert result["kv_differences"]==["0/v"]


def test_incomplete_trace_rejected(tmp_path):
    fixture(tmp_path)
    path=tmp_path/"kv.jsonl"
    path.write_text("\n".join(path.read_text().splitlines()[:-1]))
    with pytest.raises(ValueError,match="incomplete"):
        collect(tmp_path,3072,1,1)
