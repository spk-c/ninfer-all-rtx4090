"""Build all native CTest executables and run the complete inventory serially.

Invoke from the configured MSVC developer environment, after exclusive GPU
availability. Model-independent CTest and its ordinary artifact-dependent
skips are separate from explicit real-model qualification. Do not set a
global Huihui artifact for tests of unrelated architectures.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time
import xml.etree.ElementTree as ET

from adaptive_replay import require_window
from graph_budget_replay import available_host_mib
from fused_copy_replay import digest


def inventory(build):
    doc=json.loads(sp.check_output(["ctest","--test-dir",str(build),
        "--show-only=json-v1"],text=True,encoding="utf-8",timeout=60))
    tests=doc["tests"]
    names=[t["name"] for t in tests]
    if not names or len(set(names))!=len(names):
        raise ValueError("empty or duplicate CTest inventory")
    return tests


def build_targets(tests,build):
    targets={"ninfer_tests","ninfer_stage_test_runtime_dlls",
             "ninfer_native_schema_probe","ninfer_schema_normalization_probe"}
    directory=(build/"tests").resolve()
    for test in tests:
        cmd=test.get("command")
        if not cmd:
            # CTest omits command for missing executables. Most standalone
            # tests use their target name; the upload stress test deliberately
            # reuses the artifact materialization executable with extra args.
            aliases={"ninfer_artifact_selected_upload_stress_test":
                     "ninfer_artifact_materialization_test"}
            name=aliases.get(test["name"],test["name"])
        else:
            exe=Path(cmd[0])
            if exe.parent.resolve()!=directory or exe.suffix.lower()!=".exe":
                continue
            name=exe.stem
        if not re.fullmatch(r"ninfer_[A-Za-z0-9_]+",name):
            raise ValueError(f"unexpected native target: {name}")
        targets.add(name)
    return sorted(targets)


def validate_targets(targets,help_text):
    available={line.split(":",1)[0].strip() for line in help_text.splitlines()
               if ":" in line}
    missing=sorted(set(targets)-available)
    if missing:
        raise ValueError("unresolved native build targets: "+", ".join(missing))


def validate_inventory(tests,before,build):
    if {t["name"] for t in tests}!={t["name"] for t in before}:
        raise ValueError("CTest inventory changed during build")
    directory=(build/"tests").resolve()
    paths=set()
    for test in tests:
        cmd=test.get("command")
        if not cmd or not Path(cmd[0]).is_file():
            raise ValueError(f"missing executable for {test['name']}")
        for value in cmd:
            path=Path(value)
            if path.parent.resolve()==directory and path.suffix.lower()==".exe":
                if not path.is_file():
                    raise ValueError(f"missing CTest executable argument: {path.name}")
                paths.add(path)
    return sorted(paths)


def parse_junit(path,expected):
    root=ET.parse(path).getroot()
    cases=root.findall(".//testcase")
    seen=set()
    rows=[]
    for case in cases:
        name=case.get("name")
        if name not in expected or name in seen:
            raise ValueError(f"unexpected or duplicate CTest result: {name}")
        seen.add(name)
        failure=case.find("failure")
        error=case.find("error")
        skip=case.find("skipped")
        state=case.get("status")
        if failure is not None or error is not None:
            marker=failure if failure is not None else error
            status="failed"
        elif skip is not None:
            marker=skip
            status="skipped"
        elif state in ("run","passed"):
            marker=None
            status="passed"
        else:
            raise ValueError(f"unclassified CTest result: {name} ({state})")
        reason=marker.get("message","") if marker is not None else ""
        output=case.findtext("system-out","").strip()
        rows.append({"test":name,"status":status,"time_s":float(case.get("time","0")),
                     "reason":reason,"output_tail":output[-2000:] if status!="passed" else ""})
    missing=sorted(expected-seen)
    return {"expected":len(expected),"recorded":len(rows),
            "passed":sum(r["status"]=="passed" for r in rows),
            "skipped":sum(r["status"]=="skipped" for r in rows),
            "failed":sum(r["status"]=="failed" for r in rows),
            "missing":missing,"tests":rows}


def run_logged(cmd,log,env,timeout):
    print("running",cmd[0],flush=True)
    with log.open("xb") as file:
        return sp.run(cmd,env=env,stdout=file,stderr=sp.STDOUT,
                      timeout=timeout,check=False).returncode


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--dependency-bin",type=Path,required=True)
    p.add_argument("--jobs",type=int,choices=range(1,9),default=8)
    p.add_argument("--prepare-only",action="store_true",
                   help="build and freeze inventory for separately bounded CTest batches")
    p.add_argument("--test-timeout",type=int,default=1500,
                   help="default CTest timeout; explicit per-test TIMEOUT still applies")
    a=p.parse_args()
    if not 300<=a.test_timeout<=3000:
        p.error("--test-timeout must be in 300..3000 seconds")
    if os.name!="nt":p.error("native Windows required")
    root=Path(__file__).resolve().parents[2]
    build=a.build.resolve(strict=True)
    deps=a.dependency_bin.resolve(strict=True)
    if build!=(root/"build/roadmap-sm89").resolve():
        p.error("isolated roadmap build required")
    require_window(18189)
    if available_host_mib()<12288:
        raise RuntimeError("available host RAM below12GiB")
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    env={k:v for k,v in os.environ.items() if not k.startswith("NINFER_")}
    env["NINFER_VERSION"]="rtx4090-qwen-roadmap"
    env["PATH"]=os.pathsep.join(map(str,(build/"tests",build/"portable/backends/cuda13",deps)))+os.pathsep+env["PATH"]
    before=inventory(build)
    targets=build_targets(before,build)
    source=sp.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    (out/"config.json").write_text(json.dumps({"source":source,"tests":len(before),
        "targets":targets,"jobs":a.jobs,"test_parallelism":1,
        "default_test_timeout_s":a.test_timeout,"prepare_only":a.prepare_only,
        "cmake_cache_sha256":digest(build/"CMakeCache.txt"),
        "inherited_ninfer_flags":"removed","artifact_override":False},indent=2))
    (out/"inventory-before.json").write_text(json.dumps(before,indent=2))
    summary={"expected":len(before),"build_pass":False,"functional_pass":False}
    start=time.monotonic()
    try:
        help_text=sp.check_output(["cmake","--build",str(build),"--target","help"],
                                  env=env,text=True,errors="replace",timeout=60)
        (out/"build-targets.txt").write_text(help_text,encoding="utf-8")
        validate_targets(targets,help_text)
        summary["build_status"]=run_logged(["cmake","--build",str(build),"-j",str(a.jobs),
            "--target",*targets],out/"build.log",env,1800)
        if summary["build_status"]!=0:
            raise RuntimeError("native test build failed")
        after=inventory(build)
        paths=validate_inventory(after,before,build)
        (out/"inventory-after.json").write_text(json.dumps(after,indent=2))
        artifacts={str(path.relative_to(build)):digest(path) for path in paths}
        for path in sorted((build/"tests").glob("ninfer*.dll")):
            artifacts[str(path.relative_to(build))]=digest(path)
        (out/"test-artifact-hashes.json").write_text(json.dumps(artifacts,indent=2))
        summary["build_pass"]=True
        if a.prepare_only:
            summary["prepared_only"]=True
            return 0
        require_window(18189)
        if available_host_mib()<12288:
            raise RuntimeError("available host RAM below12GiB before CTest")
        junit=out/"ctest.xml"
        summary["ctest_status"]=run_logged(["ctest","--test-dir",str(build),"-j","1",
            "--output-on-failure","--timeout",str(a.test_timeout),"--output-junit",str(junit)],
            out/"ctest.log",env,3600)
        result=parse_junit(junit,{t["name"] for t in after})
        (out/"cases.json").write_text(json.dumps(result,indent=2))
        summary.update({k:v for k,v in result.items() if k!="tests"})
        summary["functional_pass"]=bool(summary["ctest_status"]==0 and
            not result["missing"] and not result["failed"] and result["passed"]>0)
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
