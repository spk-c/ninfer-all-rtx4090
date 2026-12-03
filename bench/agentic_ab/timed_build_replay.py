"""Bounded scored agent replay at equal wall-clock budgets, not fixed-work timing.

The last admitted task may finish after the window. It is checked for correctness
but does not contribute to tasks/window. Exact request hashes are separate from
semantic scoring. Repeated fixtures intentionally exercise warm prefix reuse;
this is not a real CLI session or independent cold-workload throughput.
"""
import argparse
import json
import math
import os
from pathlib import Path
import sys

from adaptive_replay import TASKS, require_window, run_arm
from graph_budget_replay import available_host_mib, require_host_headroom
from roadmap_build_replay import binary_manifest, board_min, HOST_MIB, KV_CAPACITY, BOARD_FLOOR
from fused_copy_replay import FATAL, digest


def window_score(metrics, window, duration_s, seed):
    start, deadline, end = (window[k] for k in ("start_ns","deadline_ns","end_ns"))
    if (deadline-start != duration_s*10**9 or end<start or
            window["duration_seconds"]!=duration_s):
        raise ValueError("invalid timed window")
    scores=metrics["task_scores"]
    if not scores:
        raise ValueError("no tasks")
    finished=[]
    requests=metrics["request_rows"]
    if len({r["seed"] for r in requests})!=len(requests):
        raise ValueError("duplicate request seed")
    last_done=start
    for i,score in enumerate(scores):
        if score["seed"]!=seed+31*i or score["task"]!=TASKS[i%len(TASKS)]:
            raise ValueError("task schedule mismatch")
        if not score["correct"]:
            continue
        sent,done=score["sent_ns"],score["done_ns"]
        if not last_done<=sent<=done<=end or sent>=deadline:
            raise ValueError("invalid task timestamps")
        within=done<=deadline
        if score["within_window"]!=within:
            raise ValueError("incorrect window classification")
        last_done=done
        if within:
            req=[r for r in requests if score["seed"]<=r["seed"]<score["seed"]+31]
            if not req or any(r["status"]!="ok" or not r.get("input_sha256") or
                              not r.get("output_sha256") for r in req):
                raise ValueError("missing completed task request evidence")
            finished.append({"task":score["task"],"seed":score["seed"],
                             "wall_s":score["wall_s"],
                             "requests":[[r["seed"],r["input_sha256"],r["output_sha256"]]
                                         for r in req]})
    return {"full_window":end>=deadline,"duration_seconds":duration_s,
            "elapsed_s":(end-start)/1e9,"completed_within_window":len(finished),
            "correct_total":metrics["correct_tasks"],"started_tasks":len(scores),
            "requests":metrics["requests"],"completed_requests":metrics["completed_requests"],
            "finished":finished}


def qualify(a,b):
    config_match=a["engine_comparison"]==b["engine_comparison"] and a["settings"]==b["settings"]
    safe=all(not r["fatal_diagnostics"] and math.isfinite(r["minimum_board_free_mib"]) and
             r["minimum_board_free_mib"]>=BOARD_FLOOR for r in (a,b))
    correct=all(r["replay_status"]==r["metrics_status"]==0 and
                r["full_window"] and r["correct_total"]==r["started_tasks"] and
                r["requests"]==r["completed_requests"] and r["completed_within_window"]>0
                for r in (a,b))
    common=list(zip(a["finished"],b["finished"]))
    exact=sum(x["task"]==y["task"] and x["seed"]==y["seed"] and
              x["requests"]==y["requests"] for x,y in common)
    return {"functional_pass":bool(correct and safe and config_match),
            "settings_match":config_match,"safety_pass":safe,
            "control_tasks":a["completed_within_window"],"candidate_tasks":b["completed_within_window"],
            "common_completed_tasks":len(common),"exact_common_tasks":exact,
            "same_completed_work":bool(len(a["finished"])==len(b["finished"])==exact),
            "candidate_minus_control_tasks":b["completed_within_window"]-a["completed_within_window"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--launcher",type=Path,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--control",type=Path)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--duration-seconds",type=int,default=900,choices=range(1,901))
    p.add_argument("--rep",type=int,default=0,choices=range(3))
    p.add_argument("--port",type=int,default=18189)
    a=p.parse_args()
    if sys.platform!="win32" or not 1024<=a.port<=65535:
        p.error("native Windows and unprivileged loopback port required")
    root=Path(__file__).resolve().parents[2]
    cfg=json.loads(a.launcher.read_text(encoding="utf-8-sig"))
    binaries={"control":(a.control or Path(cfg["Executable"])).resolve(strict=True),
              "candidate":a.candidate.resolve(strict=True)}
    if binaries["candidate"]!=(root/"build/roadmap-sm89/portable/ninfer-serve.exe").resolve():
        p.error("candidate must be the isolated development build")
    manifests={k:binary_manifest(v) for k,v in binaries.items()}
    if manifests["control"]==manifests["candidate"]:
        p.error("identical binaries")
    require_window(a.port)
    require_host_headroom(available_host_mib(),HOST_MIB)
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    seed=42+(a.rep+1)*10000
    order=("control","candidate") if a.rep%2==0 else ("candidate","control")
    (out/"config.json").write_text(json.dumps({
        "executables":{k:str(v) for k,v in binaries.items()},"sha256":manifests,
        "launcher_sha256":digest(a.launcher),"reference_sha256":digest(a.reference),
        "duration_seconds":a.duration_seconds,"rep":a.rep,"seed":seed,"order":order,
        "host_mib":HOST_MIB,"physical_kv":KV_CAPACITY,"task_order":TASKS,
        "board_floor_mib":BOARD_FLOOR,"experimental_flags":"off",
        "prefill_align":True,"repeated_fixture":True},indent=2))
    env={k:"" for k in os.environ if k.startswith(
        ("NINFER_EXPERIMENTAL_","NINFER_SHARED_PREFILL_","NINFER_HYBRID_",
         "NINFER_DIAGNOSTIC_","NINFER_CACHE_TRACE_","NINFER_TARGET_TRACE",
         "NINFER_PROMPT_"))}
    # Unset trace variables whose mere presence enables diagnostics. run_arm
    # accepts a full server environment only through its merge interface, so
    # remove inherited diagnostics from this dedicated driver process first.
    for k in env:
        os.environ.pop(k,None)
    env={"NINFER_EXPERIMENTAL_KV_COPY_SM89":"0",
         "NINFER_EXPERIMENTAL_SHARED_PREFILL_ARITHMETIC":"0",
         "NINFER_EXPERIMENTAL_PROMPT_SM89_WARPS":"0",
         "NINFER_KV_COPY_TRACE":"0","NINFER_PREFILL_ALIGN":"1"}
    result={"rep":a.rep,"arms":{}}
    try:
        for name in order:
            require_host_headroom(available_host_mib(),HOST_MIB)
            if binary_manifest(binaries[name])!=manifests[name]:
                raise RuntimeError("binary changed during timed replay")
            directory=out/name
            print(name,flush=True)
            row=run_arm(root,cfg|{"Executable":str(binaries[name])},directory,
                        a.reference.resolve(strict=True),False,HOST_MIB,KV_CAPACITY,
                        a.port,seed,server_env=env,startup_min_free_mib=BOARD_FLOOR,
                        duration_s=a.duration_seconds)
            metrics=json.loads((directory/"metrics.json").read_text())
            window=json.loads((directory/"scores/window.json").read_text())
            start=json.loads((directory/"journal.jsonl").read_text(encoding="utf-8").splitlines()[0])
            log=(directory/"server.log").read_text(encoding="utf-8",errors="replace")
            row.update(window_score(metrics,window,a.duration_seconds,seed))
            row.update(version=start["version"],minimum_board_free_mib=board_min(directory/"gpu.csv"),
                       fatal_diagnostics=[s for s in FATAL if s in log.lower()],
                       settings={k:start["engine"][k] for k in (
                        "fast_prefill_kernel","prefill_a8","mlp_a8_decode",
                        "proposal_head","vision","prefix_reuse","context_cache",
                        "ngram_native_sessions","structured_output")})
            row["settings"]["sampling_defaults"]=start["sampling_defaults"]
            result["arms"][name]=row
            (out/"result.json").write_text(json.dumps(result,indent=2))
            print(name,row["completed_within_window"],row["correct_total"],
                  row["minimum_board_free_mib"],flush=True)
        result.update(qualify(result["arms"]["control"],result["arms"]["candidate"]))
    except Exception as exc:
        result["error"]=str(exc)
        print("aborted:",str(exc),flush=True)
    finally:
        (out/"result.json").write_text(json.dumps(result,indent=2))
    print({k:v for k,v in result.items() if k!="arms"},flush=True)
    return 0 if result.get("functional_pass") else 1


if __name__=="__main__":
    raise SystemExit(main())
