"""Bounded full native qualification with independent, complete JUnit batches.

Historical durations guide grouping only; no explicit CMake TIMEOUT is reduced.
A batch with missing results, new skips, altered artifacts, or timeout is not
qualified. Resume with another invocation, never overwrite a failed batch.
"""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess as sp
import sys
import time
import xml.etree.ElementTree as ET

from adaptive_replay import require_window
from graph_budget_replay import available_host_mib
from fused_copy_replay import digest
from native_release_regression import inventory, validate_inventory, parse_junit
from native_release_recheck import verify_artifacts


def plan_batches(tests, previous, target=1000):
    names=[t["name"] for t in tests]
    old=previous["tests"]
    if not previous["coverage_complete"] or not previous["functional_pass"]:
        raise ValueError("historical coverage is not qualified")
    lookup={r["test"]:r for r in old}
    if len(lookup)!=len(old) or len(set(names))!=len(names) or set(names)!=set(lookup):
        raise ValueError("historical and current inventories differ")
    groups=[]
    group=[]
    total=0.
    for name in names:
        row=lookup[name]
        if row["status"] not in ("passed","skipped"):
            raise ValueError("unexpected historical status")
        seconds=float(row["history"][-1]["time_s"])
        if not math.isfinite(seconds) or seconds<0:
            raise ValueError("invalid historical duration")
        cost=max(1.,seconds)
        if group and total+cost>target:
            groups.append({"tests":group,"estimated_s":total})
            group=[]
            total=0.
        group.append(name)
        total+=cost
    if group:
        groups.append({"tests":group,"estimated_s":total})
    return groups


def summarize(tests, previous, batches):
    expected={t["name"] for t in tests}
    old_skips={r["test"] for r in previous["tests"] if r["status"]=="skipped"}
    seen={}
    for batch in batches:
        for row in batch:
            name=row["test"]
            if name not in expected or name in seen:
                raise ValueError("unexpected or duplicate batch result")
            seen[name]=row
    missing=sorted(expected-set(seen))
    new_skips=sorted(n for n,r in seen.items() if r["status"]=="skipped" and n not in old_skips)
    passed=sum(r["status"]=="passed" for r in seen.values())
    skipped=sum(r["status"]=="skipped" for r in seen.values())
    failed=len(seen)-passed-skipped
    return {"expected":len(expected),"recorded":len(seen),"passed":passed,"skipped":skipped,
            "failed":failed,"missing":missing,"new_skips":new_skips,
            "functional_pass":not missing and not new_skips and not failed and passed>0,
            "release_approved":False}


def ctest_command(build, selection, junit):
    return ["ctest","--test-dir",str(build.resolve()),"-j","1",
            "--tests-from-file",str(selection.resolve()),"--output-on-failure",
            "--timeout","1500","--output-junit",str(junit.resolve())]


def run_batch(build, base, out, group, deps, expected):
    require_window(18189)
    active=sp.check_output(["tasklist","/FO","CSV","/NH"],text=True,errors="replace").lower()
    if '"ctest.exe"' in active or available_host_mib()<12288:
        raise RuntimeError("another CTest run active or host RAM below12GiB")
    verify_artifacts(build,expected)
    # CTest changes its working directory to --test-dir before reading
    # selection and JUnit paths. Resolve both before constructing the command.
    out=out.resolve()
    out.mkdir(exist_ok=False)
    selection=out/"selection.txt"
    selection.write_text("\n".join(group["tests"])+"\n",encoding="utf-8")
    (out/"config.json").write_text(json.dumps({"tests":group["tests"],
        "inventory_sha256":digest(base/"inventory-after.json"),
        "artifact_manifest_sha256":digest(base/"test-artifact-hashes.json"),
        "historical_estimate_s":group["estimated_s"],
        "default_test_timeout_s":1500,"wall_timeout_s":3000},indent=2))
    env={k:v for k,v in os.environ.items() if not k.upper().startswith("NINFER_")}
    env["PATH"]=os.pathsep.join(map(str,(build/"tests",build/"portable/backends/cuda13",deps)))+os.pathsep+env["PATH"]
    junit=out/"ctest.xml"
    status={"complete":False}
    try:
        with (out/"ctest.log").open("xb") as log:
            proc=sp.Popen(ctest_command(build,selection,junit),env=env,
                          stdout=log,stderr=sp.STDOUT)
            try:
                status["ctest_status"]=proc.wait(timeout=3000)
            except sp.TimeoutExpired:
                sp.run(["taskkill","/PID",str(proc.pid),"/T","/F"],
                       stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=20,check=True)
                proc.wait(timeout=20)
                raise
        result=parse_junit(junit,set(group["tests"]))
        verify_artifacts(build,expected)
        (out/"cases.json").write_text(json.dumps(result,indent=2))
        status.update({k:v for k,v in result.items() if k!="tests"})
        status["complete"]=not result["missing"]
        status["functional_pass"]=bool(status["complete"] and status["ctest_status"]==0 and not result["failed"])
    except (OSError,ValueError,RuntimeError,sp.SubprocessError,ET.ParseError) as exc:
        status["error"]=str(exc)
        status["functional_pass"]=False
        print("batch aborted:",str(exc),flush=True)
    finally:
        (out/"summary.json").write_text(json.dumps(status,indent=2))
    return status


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--base",type=Path,required=True)
    p.add_argument("--previous",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--dependency-bin",type=Path,required=True)
    p.add_argument("--batch",type=int)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[2]
    build=a.build.resolve(strict=True)
    base=a.base.resolve(strict=True)
    if os.name!="nt" or build!=(root/"build/roadmap-sm89").resolve():
        p.error("isolated native Windows build required")
    prep=json.loads((base/"summary.json").read_text())
    if not prep.get("prepared_only") or not prep.get("build_pass"):
        raise ValueError("build preparation incomplete")
    tests=json.loads((base/"inventory-after.json").read_text())
    before=inventory(build)
    validate_inventory(before,tests,build)
    if tests!=before:
        raise ValueError("CTest inventory changed")
    expected=json.loads((base/"test-artifact-hashes.json").read_text())
    verify_artifacts(build,expected)
    previous=json.loads(a.previous.read_text())
    groups=plan_batches(tests,previous)
    a.out=a.out.resolve()
    a.out.mkdir(parents=True,exist_ok=True)
    plan={"groups":groups,"source":json.loads((base/"config.json").read_text())["source"],
          "inventory_sha256":digest(base/"inventory-after.json"),
          "artifact_manifest_sha256":digest(base/"test-artifact-hashes.json"),
          "historical_evidence_sha256":digest(a.previous)}
    file=a.out/"plan.json"
    if file.exists():
        if json.loads(file.read_text())!=plan:raise ValueError("batch plan changed")
    else:file.write_text(json.dumps(plan,indent=2))
    if a.batch is not None:
        if not 0<=a.batch<len(groups):p.error("batch out of range")
        result=run_batch(build,base,a.out/f"batch-{a.batch}",groups[a.batch],
                         a.dependency_bin.resolve(strict=True),expected)
        print("batch",a.batch,result,flush=True)
    rows=[]
    for i,group in enumerate(groups):
        d=a.out/f"batch-{i}"
        if not (d/"summary.json").exists():continue
        s=json.loads((d/"summary.json").read_text())
        if not s.get("complete"):continue
        if s.get("ctest_status")!=0 and s.get("failed")==0:
            raise ValueError("nonzero CTest status without recorded failure")
        cfg=json.loads((d/"config.json").read_text())
        if any(cfg[k]!=plan[k] for k in ("inventory_sha256","artifact_manifest_sha256")):
            raise ValueError("batch provenance changed")
        if cfg["tests"]!=group["tests"]:raise ValueError("batch selection changed")
        r=parse_junit(d/"ctest.xml",set(group["tests"]))
        if any(s[k]!=r[k] for k in ("expected","recorded","passed","skipped","failed","missing")):
            raise ValueError("batch summary differs from JUnit")
        rows.append(r["tests"])
    verdict=summarize(tests,previous,rows)
    verdict["batch_count"]=len(groups)
    verdict["completed_batches"]=len(rows)
    (a.out/"summary.json").write_text(json.dumps(verdict,indent=2))
    print({k:v for k,v in verdict.items() if k!="missing"},flush=True)
    if a.batch is None:
        return 0 if verdict["functional_pass"] else 1
    return 0 if result.get("functional_pass") and not verdict["new_skips"] else 1


if __name__=="__main__":
    raise SystemExit(main())
