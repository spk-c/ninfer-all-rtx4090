"""Run focused native hybrid cache regressions serially on both rotated codecs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import time
from adaptive_replay import require_window
from graph_budget_replay import available_host_mib

SCENARIOS=("interleaved","lease-park","coalesce","restore-exact-dflash2",
           "turns-device-only","persist-dflash2")
CODECS=("rk8v4","rk4v4")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--artifact",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--matched-partition",action="store_true",
                   help="separate coalesce-only control with exact requested prefill width")
    a=p.parse_args()
    root=Path(__file__).resolve().parents[2]
    build=a.build.resolve(strict=True)
    artifact=a.artifact.resolve(strict=True)
    exe=(build/"tests/ninfer_tests.exe").resolve(strict=True)
    out=a.out.resolve()
    require_window(18189)
    out.mkdir(parents=True,exist_ok=False)
    env={k:v for k,v in os.environ.items() if not k.startswith(
        ("NINFER_HYBRID_","NINFER_EXPERIMENTAL_","NINFER_SHARED_PREFILL_","NINFER_PROMPT_",
         "NINFER_DIAGNOSTIC_","NINFER_CACHE_TRACE_","NINFER_TARGET_TRACE",
         "NINFER_PREFILL_ALIGN"))}
    scenarios=("coalesce",) if a.matched_partition else SCENARIOS
    env["NINFER_PREFILL_ALIGN"]="0" if a.matched_partition else "1"
    env["PATH"]=os.pathsep.join(map(str,(build/"tests",build/"portable/backends/cuda13")))+os.pathsep+env["PATH"]
    env.update(NINFER_TEST_ARTIFACT=str(artifact),NINFER_HYBRID_GDN_FP16="1")
    with exe.open("rb") as f:sha=hashlib.file_digest(f,"sha256").hexdigest()
    (out/"config.json").write_text(json.dumps({"test_sha256":sha,"artifact":str(artifact),
        "scenarios":scenarios,"codecs":CODECS,"prefill_align":env["NINFER_PREFILL_ALIGN"],
        "source":sp.check_output(
        ["git","rev-parse","HEAD"],cwd=root,text=True).strip()},indent=2))
    results=[]
    for codec in CODECS:
        for scenario in scenarios:
            row={"codec":codec,"scenario":scenario}
            results.append(row)
            try:
                require_window(18189)
                row["host_before_mib"]=available_host_mib()
                if row["host_before_mib"]<6144:
                    raise RuntimeError("available host RAM below 6 GiB")
                log=out/f"{codec}-{scenario}.log"
                start=time.monotonic()
                print(codec,scenario,flush=True)
                with log.open("xb") as f:
                    status=sp.run([str(exe),"ninfer_qwen3_5_hybrid_prefix_real_test"],
                        cwd=root,env=env|{"NINFER_HYBRID_KV_DTYPE":codec,
                            "NINFER_HYBRID_REAL_SCENARIO":scenario},
                        stdout=f,stderr=sp.STDOUT,timeout=360).returncode
                row.update(status=status,wall_s=time.monotonic()-start,
                           passed=status==0 and "hybrid prefix real tests passed" in
                           log.read_text(encoding="utf-8",errors="replace"))
                print(row,flush=True)
            except (RuntimeError,OSError,sp.TimeoutExpired) as exc:
                row["error"]=str(exc)
                (out/"results.json").write_text(json.dumps(results,indent=2))
                raise
            finally:
                (out/"results.json").write_text(json.dumps(results,indent=2))
    summary={"expected":len(CODECS)*len(scenarios),"matched_partition":a.matched_partition,
             "passed":sum(bool(r.get("passed")) for r in results)}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(summary,flush=True)
    return 0 if summary["passed"]==summary["expected"] else 1


if __name__=="__main__":
    raise SystemExit(main())
