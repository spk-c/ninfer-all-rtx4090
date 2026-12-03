"""Recheck selected native cases against frozen artifacts without rebuilding.

Preserve the original CTest outcome. A successful retry is separate evidence,
not a mutation of the original report. Use bounded batches in an exclusive
test window; do not reduce numerical coverage or shorten explicit test limits.
"""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess as sp
import time
import xml.etree.ElementTree as ET

from adaptive_replay import require_window
from graph_budget_replay import available_host_mib
from fused_copy_replay import digest
from native_release_regression import inventory, validate_inventory, parse_junit, run_logged


def verify_artifacts(build, expected):
    if not expected:
        raise ValueError("empty artifact manifest")
    for name,sha in expected.items():
        path=(build/name).resolve()
        if not path.is_relative_to(build.resolve()) or not path.is_file():
            raise ValueError(f"missing or invalid frozen artifact: {name}")
        if digest(path)!=sha:
            raise ValueError(f"frozen artifact changed: {name}")


def select(tests,names,default_timeout,wall_timeout,allow_batch_wall_cap=False):
    lookup={t["name"]:t for t in tests}
    if not names or len(set(names))!=len(names) or not set(names)<=lookup.keys():
        raise ValueError("invalid or duplicate recheck selection")
    limits=[]
    for name in names:
        properties={p["name"]:p["value"] for p in lookup[name].get("properties",[])}
        limit=properties.get("TIMEOUT",default_timeout)
        if not isinstance(limit,(int,float)) or not math.isfinite(limit) or limit<=0:
            raise ValueError(f"invalid or unbounded test timeout: {name}")
        limits.append(limit)
    # Allow bounded batches within SentinelX's one-hour job limit.
    if max(limits)+60>wall_timeout or (not allow_batch_wall_cap and sum(limits)+60>wall_timeout):
        raise ValueError("selected test timeout budget exceeds bounded recheck window; split batch")
    return list(names)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--base",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--dependency-bin",type=Path,required=True)
    p.add_argument("--tests",nargs="+",required=True)
    p.add_argument("--test-timeout",type=int,default=1500)
    p.add_argument("--wall-timeout",type=int,default=3000)
    p.add_argument("--allow-batch-wall-cap",action="store_true",
                   help="allow aggregate declared test limits above wall cap; an interrupted batch remains incomplete")
    a=p.parse_args()
    if os.name!="nt" or not 300<=a.test_timeout<=3000 or not 360<=a.wall_timeout<=3300:
        p.error("native Windows and bounded timeouts required")
    root=Path(__file__).resolve().parents[2]
    build=a.build.resolve(strict=True)
    base=a.base.resolve(strict=True)
    deps=a.dependency_bin.resolve(strict=True)
    if build!=(root/"build/roadmap-sm89").resolve():
        p.error("isolated roadmap build required")
    require_window(18189)
    active=sp.check_output(["tasklist","/FO","CSV","/NH"],text=True,errors="replace").lower()
    if '"ctest.exe"' in active:
        raise RuntimeError("another CTest run is active")
    if available_host_mib()<12288:
        raise RuntimeError("available host RAM below12GiB")
    old=json.loads((base/"inventory-after.json").read_text())
    expected=json.loads((base/"test-artifact-hashes.json").read_text())
    before=inventory(build)
    validate_inventory(before,old,build)
    if before!=old:
        raise ValueError("CTest commands or properties changed since original run")
    verify_artifacts(build,expected)
    names=select(before,a.tests,a.test_timeout,a.wall_timeout,a.allow_batch_wall_cap)
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    selection=out/"selection.txt"
    selection.write_text("\n".join(names)+"\n",encoding="utf-8")
    config={"source_evidence":str(base),"artifact_manifest_sha256":digest(base/"test-artifact-hashes.json"),
            "inventory_sha256":digest(base/"inventory-after.json"),"tests":names,
            "default_test_timeout_s":a.test_timeout,"wall_timeout_s":a.wall_timeout,
            "test_parallelism":1,"allow_batch_wall_cap":a.allow_batch_wall_cap}
    (out/"config.json").write_text(json.dumps(config,indent=2))
    env={k:v for k,v in os.environ.items() if not k.startswith("NINFER_")}
    env["PATH"]=os.pathsep.join(map(str,(build/"tests",build/"portable/backends/cuda13",deps)))+os.pathsep+env["PATH"]
    summary={"functional_pass":False,"expected":len(names)}
    start=time.monotonic()
    try:
        junit=out/"ctest.xml"
        summary["ctest_status"]=run_logged(["ctest","--test-dir",str(build),"-j","1",
            "--tests-from-file",str(selection),"--output-on-failure","--timeout",
            str(a.test_timeout),"--output-junit",str(junit)],out/"ctest.log",env,a.wall_timeout)
        result=parse_junit(junit,set(names))
        (out/"cases.json").write_text(json.dumps(result,indent=2))
        summary.update({k:v for k,v in result.items() if k!="tests"})
        verify_artifacts(build,expected)
        summary["functional_pass"]=bool(summary["ctest_status"]==0 and
            not result["missing"] and not result["failed"] and not result["skipped"] and
            result["passed"]==len(names))
    except (RuntimeError,ValueError,OSError,sp.SubprocessError,ET.ParseError) as exc:
        summary["error"]=str(exc)
        print("aborted:",str(exc),flush=True)
    finally:
        summary["elapsed_s"]=time.monotonic()-start
        (out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(summary,flush=True)
    return 0 if summary["functional_pass"] else 1


if __name__=="__main__":
    raise SystemExit(main())
