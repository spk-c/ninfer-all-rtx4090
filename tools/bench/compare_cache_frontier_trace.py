"""Compare logical cache/state bytes at a single frontier, preserving trace order.

Focused on the single-rank Qwen D256/H24/KV4 fixture. Hidden is reported
separately because nonfinal chunks need not refresh continuation hidden.
"""
import argparse
import hashlib
import itertools
import json
from pathlib import Path


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def collect(root, frontier, gdn_layers=48, attention_layers=16):
    kinds={f"chunk-{frontier}", f"resume-{frontier}"}
    states=[]
    for row in records(root/"index.jsonl"):
        kind=row["kind"]
        prefix=next((k for k in kinds if kind.startswith(k+"-")),None)
        if prefix is None:
            continue
        name=kind[len(prefix)+1:]+"/"+row["name"]
        if name=="gdn-0/conv":
            states.append({"kind":prefix,"state":{},"kv":{}})
        if not states or states[-1]["kind"]!=prefix or name in states[-1]["state"]:
            raise ValueError(f"unexpected state record: {kind}/{name}")
        states[-1]["state"][name]=fingerprint(root,row,("dtype","shape"))
    expected={f"gdn-{i}/{plane}" for i in range(gdn_layers) for plane in ("conv","recurrent")}
    expected.add("state/hidden")
    kv_groups=[]
    for row in records(root/"kv.jsonl"):
        if row["kind"] not in kinds or row["frontier"]!=frontier:
            raise ValueError("unexpected KV frontier")
        name=f"{row['layer']}/{row['name']}"
        if name=="0/k":
            kv_groups.append({"kind":row["kind"],"kv":{}})
        if not kv_groups or kv_groups[-1]["kind"]!=row["kind"] or name in kv_groups[-1]["kv"]:
            raise ValueError(f"unexpected KV record: {name}")
        kv_groups[-1]["kv"][name]=fingerprint(root,row,("dtype","leading","frontier","heads"))
    if not states or len(states)!=len(kv_groups):
        raise ValueError("state/KV occurrence counts differ or missing trace")
    expected_kv={f"{i}/{name}" for i in range(attention_layers) for name in
                 ("k","v","kscale","vscale")}
    for state,kv in zip(states,kv_groups):
        if (state["kind"]!=kv["kind"] or set(state["state"])!=expected or
                set(kv["kv"])!=expected_kv):
            raise ValueError("incomplete or misordered occurrence")
        state["kv"]=kv["kv"]
    return states


def fingerprint(root,row,fields):
    path=root/row["file"]
    if path.parent.resolve()!=root.resolve() or not path.is_file() or path.stat().st_size==0:
        raise ValueError("missing or invalid trace payload")
    with path.open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    return {"bytes":path.stat().st_size,"sha256":digest,
            "metadata":{key:row[key] for key in fields}}


def compare(states):
    pairs=[]
    for i,j in itertools.combinations(range(len(states)),2):
        a,b=states[i],states[j]
        state_diff=sorted(k for k in a["state"] if a["state"][k]!=b["state"][k])
        kv_diff=sorted(k for k in a["kv"] if a["kv"][k]!=b["kv"][k])
        pairs.append({"left":i,"right":j,"kinds":[a["kind"],b["kind"]],
                      "state_fields":len(a["state"]),"state_differences":state_diff,
                      "gdn_differences":sum(k.startswith("gdn-") for k in state_diff),
                      "hidden_differs":"state/hidden" in state_diff,
                      "kv_fields":len(a["kv"]),"kv_differences":kv_diff})
    return pairs


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace",type=Path)
    p.add_argument("--frontier",type=int,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    states=collect(a.trace,a.frontier)
    result={"frontier":a.frontier,"occurrences":[s["kind"] for s in states],
            "comparisons":compare(states)}
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()
