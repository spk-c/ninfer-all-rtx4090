"""Matched native Nsight Systems prefill/decode phase screen.

Profile one measured repetition after warmup. No cache reuse, serving or
throughput claims based on instrumented time alone.
"""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess as sp
import sys

from adaptive_replay import require_window
from graph_budget_replay import available_host_mib


def union(intervals):
    merged = []
    for start, end in sorted(intervals):
        if end < start:
            raise ValueError("invalid interval")
        if end == start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def overlap(left, right):
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        start, end = max(left[i][0], right[j][0]), min(left[i][1], right[j][1])
        if start < end:
            result.append((start, end))
        if left[i][1] <= right[j][1]:
            i += 1
        else:
            j += 1
    return result


def duration(intervals):
    return sum(end-start for start,end in intervals)


def summarize(path):
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        events = db.execute("""
            SELECT COALESCE(N.text,S.value),N.start,N.end
            FROM NVTX_EVENTS N LEFT JOIN StringIds S ON S.id=N.textId
            WHERE N.end IS NOT NULL
        """).fetchall()
        measured = [(s,e) for name,s,e in events if name and name.startswith("bench.measured/")]
        if len(measured) != 1:
            raise ValueError("expected exactly one measured NVTX range")
        measured = union(measured)
        kernels = db.execute("""
            SELECT K.start,K.end,S.value FROM CUPTI_ACTIVITY_KIND_KERNEL K
            JOIN StringIds S ON S.id=K.demangledName
        """).fetchall()
        if not kernels:
            raise ValueError("no GPU kernels")
        gpu = union((s,e) for s,e,_ in kernels)
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        transfers = [interval for name in ("CUPTI_ACTIVITY_KIND_MEMCPY","CUPTI_ACTIVITY_KIND_MEMSET")
                     if name in tables for interval in db.execute(f"SELECT start,end FROM {name}")]
        activity = union(gpu+transfers)
        phases = {}
        for label in ("measured","prefill","decode","device.wait","program.submit","cuda_graph.launch"):
            ranges = measured if label=="measured" else overlap(
                measured,union((s,e) for name,s,e in events if name==label))
            if label in ("prefill","decode") and not ranges:
                raise ValueError(f"missing phase: {label}")
            wall = duration(ranges)
            kernel = duration(overlap(ranges,gpu))
            active = duration(overlap(ranges,activity))
            # Sum per-kernel overlap separately from union; overlapping streams
            # can make summed kernel duration larger than phase wall time.
            counts = collections.defaultdict(lambda:[0,0])
            for s,e,name in kernels:
                ns = duration(overlap(ranges,[(s,e)]))
                if ns:
                    counts[name][0] += ns
                    counts[name][1] += 1
            phases[label] = {"wall_ms":wall/1e6,"kernel_union_ms":kernel/1e6,
                "activity_union_ms":active/1e6,"gpu_idle_ms":(wall-active)/1e6,
                "kernel_sum_ms":sum(v[0] for v in counts.values())/1e6,
                "top_kernels":[{"name":k,"sum_ms":v[0]/1e6,"calls":v[1]}
                               for k,v in sorted(counts.items(),key=lambda x:-x[1][0])[:12]]}
        return phases


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--control",type=Path,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--nsys",type=Path,required=True)
    p.add_argument("--artifact",type=Path,required=True)
    p.add_argument("--corpus",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    binaries={k:v.resolve(strict=True) for k,v in (("control",a.control),("candidate",a.candidate))}
    nsys=a.nsys.resolve(strict=True)
    artifact=a.artifact.resolve(strict=True)
    corpus=a.corpus.resolve(strict=True)
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    env=os.environ.copy()
    for k in list(env):
        if k.startswith(("NINFER_EXPERIMENTAL_","NINFER_SHARED_PREFILL_","NINFER_HYBRID_")):
            env.pop(k)
    env.pop("NINFER_TARGET_TRACE",None)
    env["NINFER_KV_COPY_TRACE"]="0"
    def sha(p):
        with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
    config={"binaries":{k:str(v) for k,v in binaries.items()},
            "sha256":{k:{str(x.name):sha(x) for x in (v,
                v.parent/"backends/cuda13/ninfer-runtime.dll",
                v.parent/"backends/cuda13/ninfer_kernels.dll")} for k,v in binaries.items()},
            "corpus_sha256":sha(corpus),"artifact":str(artifact),
            "contexts":[32768,131072],"output":512,"warmup":1}
    (out/"config.json").write_text(json.dumps(config,indent=2))
    results=[]
    for context in config["contexts"]:
        for name in (("control","candidate") if context==32768 else ("candidate","control")):
            require_window(18189)
            if available_host_mib()<6144:raise RuntimeError("available host RAM below 6 GiB")
            exe=binaries[name]
            label=f"{context}-{name}"
            prefix=out/label
            report=prefix.with_suffix(".json")
            cmd=[str(nsys),"profile","--trace=cuda,nvtx","--sample=none","--cpuctxsw=none",
                 "--cuda-graph-trace=node","--capture-range=cudaProfilerApi",
                 "--capture-range-end=stop","--export=sqlite","--output",str(prefix),
                 str(exe),"--weights",str(artifact),"--corpus",str(corpus),
                 "--kv-dtype","rk8v4","--max-ctx","196608","--prefill-chunk","4096",
                 "--spec","dflash2","--draft-tokens","7","--ngram-draft-tokens","24",
                 "--ngram-min-match","12","--gdn-state-fp16","-pg",f"{context},512",
                 "-r","1","--warmup","1","-o","json","--output-file",str(report),
                 "--profile-measured"]
            (out/f"{label}.command.json").write_text(json.dumps(cmd,indent=2))
            print(label,flush=True)
            with (out/f"{label}.log").open("xb") as f:
                sp.run(cmd,cwd=exe.parent,env=env,stdout=f,stderr=sp.STDOUT,check=True,timeout=420)
            phases=summarize(prefix.with_suffix(".sqlite"))
            results.append({"context":context,"arm":name,"phases":phases})
            (out/"results.json").write_text(json.dumps(results,indent=2))
            print(label,{k:round(v["wall_ms"],2) for k,v in phases.items()},flush=True)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
