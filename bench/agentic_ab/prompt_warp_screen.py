"""Screen existing unsplit SM89 RK8V4 prompt CTA shapes, not a release benchmark."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess as sp
import sys

from adaptive_replay import require_window
from graph_budget_replay import available_host_mib
from fused_copy_replay import digest

CONTEXTS = (0, 28672, 61440, 126976, 192512)
WIDTH = 4096
CAPACITY = 196608
ROUTE = re.compile(r"\[prompt-warp\] width=(\d+) keys=(\d+) warps=(\d+) splits=(\d+)")


def read_arm(path, log, forced):
    routes = {(int(w), int(k), int(n), int(s))
              for w, k, n, s in ROUTE.findall(log)}
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            context = int(r["row_contexts"])
            if context in rows or context not in CONTEXTS:
                raise ValueError("unexpected context")
            if (r["entry"], r["geometry"], r["kv_dtype"], r["execution"], r["cache"],
                r["mapping"], r["gate"], int(r["B"]), int(r["W"]), int(r["table_capacity"]),
                int(r["envelope_max"]), int(r["graph_calls"])) != (
                    "append", "d256-h24-kv4", "rk8v4", "graph", "cold",
                    "fragmented", "off", 1, WIDTH, CAPACITY, context+WIDTH, 1):
                raise ValueError("unexpected configuration")
            timing = float(r["median_us"])
            if not math.isfinite(timing) or timing <= 0 or int(r["graph_nodes"]) <= 0:
                raise ValueError("invalid graph timing")
            if int(r["output_hash"], 16) == 0:
                raise ValueError("missing output hash")
            observed = {n for w,k,n,s in routes if w==WIDTH and k==context+WIDTH and s==1}
            if len(observed)!=1 or not observed <= {4,8} or (forced and observed!={forced}):
                raise ValueError(f"unverified unsplit prompt shape at {context}: {observed}")
            rows[context]={"median_us":timing,"output_hash":r["output_hash"],
                           "warps":observed.pop(),"graph_nodes":int(r["graph_nodes"]),
                           "workspace_bytes":int(r["workspace_bytes"])}
    if set(rows)!=set(CONTEXTS):
        raise ValueError("incomplete context coverage")
    return rows


def compare(arms):
    cases=[]
    for context in CONTEXTS:
        a,b,c=(arms[str(n)][context] for n in (0,4,8))
        cases.append({"context":context,"auto":a,"w4":b,"w8":c,
                      "same_hash":a["output_hash"]==b["output_hash"]==c["output_hash"],
                      "w4_change_pct":100*(b["median_us"]/a["median_us"]-1),
                      "w8_change_pct":100*(c["median_us"]/a["median_us"]-1)})
    return cases


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    exe=a.probe.resolve(strict=True)
    require_window(18189)
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    env=os.environ.copy()
    for k in list(env):
        if k.startswith(("NINFER_PROMPT_","NINFER_EXPERIMENTAL_","NINFER_SHARED_PREFILL_")):
            env.pop(k)
    env.update({"NINFER_PROMPT_SPLITS":"0","NINFER_PROMPT_WARP_TRACE":"1"})
    env["PATH"]=os.pathsep.join(map(str,(exe.parent,exe.parent.parent/"portable/backends/cuda13")))+os.pathsep+env["PATH"]
    (out/"config.json").write_text(json.dumps({"probe":str(exe),"sha256":digest(exe),
        "contexts":CONTEXTS,"width":WIDTH,"capacity":CAPACITY,"warmup":3,"repeat":11,
        "forced_splits":0,"order":[[0,4,8],[8,4,0],[4,0,8]]},indent=2))
    results=[]
    for rep,order in enumerate(((0,4,8),(8,4,0),(4,0,8))):
        row={"rep":rep,"arms":{}}
        results.append(row)
        try:
            for n in order:
                require_window(18189)
                if available_host_mib()<6144:raise RuntimeError("available host RAM below 6 GiB")
                label=f"{rep}-{n}"
                path=out/f"{label}.csv"
                log=out/f"{label}.log"
                cmd=[str(exe),"--entry","append","--geometry","d256-h24-kv4",
                     "--kv-dtype","rk8v4","--batch","1","--tokens",str(WIDTH),
                     "--context",",".join(map(str,CONTEXTS)),"--mapping","fragmented",
                     "--execution","graph","--cache","cold","--gate","off","--fast-prompt",
                     "--table-capacity",str(CAPACITY),"--warmup","3","--repeat","11",
                     "--check-output","--csv-out",str(path)]
                print(label,flush=True)
                with log.open("xb") as f:
                    sp.run(cmd,env=env|{"NINFER_EXPERIMENTAL_PROMPT_SM89_WARPS":str(n)},
                           stdout=f,stderr=sp.STDOUT,check=True,timeout=300)
                row["arms"][str(n)]=read_arm(path,log.read_text(encoding="utf-8",errors="replace"),n)
            row["cases"]=compare(row["arms"])
        finally:
            (out/"results.json").write_text(json.dumps(results,indent=2))
    summary={}
    for context in CONTEXTS:
        cases=[c for r in results for c in r["cases"] if c["context"]==context]
        summary[str(context)]={"matching_hashes":sum(c["same_hash"] for c in cases),
            "w4_median_change_pct":statistics.median(c["w4_change_pct"] for c in cases),
            "w8_median_change_pct":statistics.median(c["w8_change_pct"] for c in cases),
            "auto_warps":[c["auto"]["warps"] for c in cases]}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(summary,flush=True)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
