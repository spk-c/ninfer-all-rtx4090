"""Combine interrupted CTest console evidence with a frozen-artifact continuation.

Never fabricate a replacement JUnit report. Retain the original timeout and
label the source of every latest result. A running continuation is provisional.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from fused_copy_replay import digest
from native_release_regression import parse_junit

ROW=re.compile(r"^\s*(\d+)/(\d+) Test\s+#\s*(\d+):\s+(\S+)\s+\.+\s*"
               r"(Passed|\*\*\*Skipped|\*\*\*Timeout|\*\*\*Failed)\s+"
               r"(\d+(?:\.\d+)?) sec\s*$")


def console_records(text, inventory, selected=None):
    names=[t["name"] for t in inventory]
    if not names or len(set(names))!=len(names):
        raise ValueError("invalid inventory")
    expected=names if selected is None else selected
    if len(set(expected))!=len(expected) or not set(expected)<=set(names):
        raise ValueError("invalid selected tests")
    index={name:i+1 for i,name in enumerate(names)}
    rows=[]
    for line in text.splitlines():
        if not re.match(r"^\s*\d+/\d+ Test\s+#",line):
            continue
        m=ROW.fullmatch(line)
        if not m:
            raise ValueError("unrecognized CTest terminal record: "+line)
        ordinal,total,number,name,raw,seconds=m.groups()
        if (int(total)!=len(expected) or int(ordinal)!=len(rows)+1 or
                len(rows)>=len(expected) or name!=expected[len(rows)] or
                int(number)!=index[name]):
            raise ValueError("CTest console order or inventory mismatch")
        status={"Passed":"passed","***Skipped":"skipped",
                "***Timeout":"timeout","***Failed":"failed"}[raw]
        rows.append({"test":name,"status":status,"time_s":float(seconds),
                     "evidence":"console"})
    return rows


def combine(inventory, original, continuation, *, junit_complete=False,
            continuation_verified=False):
    names=[t["name"] for t in inventory]
    old={x["test"]:x for x in original}
    new={x["test"]:x for x in continuation}
    expected=set(names)
    if len(old)!=len(original) or len(new)!=len(continuation):
        raise ValueError("duplicate result")
    retry={n for n in names if n not in old or old[n]["status"] not in ("passed","skipped")}
    if not set(old)<=expected or not set(new)<=retry:
        raise ValueError("unexpected continuation result")
    rows=[]
    for n in names:
        history=[]
        if n in old:history.append(dict(old[n],run="original"))
        if n in new:history.append(dict(new[n],run="continuation"))
        status=history[-1]["status"] if history else "missing"
        rows.append({"test":n,"status":status,"history":history})
    counts=Counter(r["status"] for r in rows)
    # A successful console line is useful evidence, but final qualification
    # requires the continuation JUnit and completed post-run hash check.
    complete=not counts["missing"] and junit_complete and continuation_verified
    return {"expected":len(names),"original_console_records":len(original),
            "continuation_records":len(continuation),
            "passed":counts["passed"],"skipped":counts["skipped"],
            "failed":counts["failed"],"timeouts":counts["timeout"],
            "missing":counts["missing"],"historical_timeouts":sum(
                x["status"]=="timeout" for x in original),
            "coverage_complete":bool(complete),
            "functional_pass":bool(complete and not counts["failed"] and not counts["timeout"]
                                   and counts["passed"]>0),
            "original_junit_available":False,"release_approved":False,"tests":rows}


def load(base,retry):
    inv=base/"inventory-after.json"
    manifest=base/"test-artifact-hashes.json"
    inventory=json.loads(inv.read_text())
    original=console_records((base/"ctest.log").read_text(errors="replace"),inventory)
    cfg=json.loads((retry/"config.json").read_text())
    if (Path(cfg["source_evidence"]).resolve()!=base.resolve() or
            cfg["inventory_sha256"]!=digest(inv) or
            cfg["artifact_manifest_sha256"]!=digest(manifest)):
        raise ValueError("continuation provenance mismatch")
    old={r["test"]:r for r in original}
    expected=[t["name"] for t in inventory if t["name"] not in old or
              old[t["name"]]["status"] not in ("passed","skipped")]
    if cfg["tests"]!=expected:
        raise ValueError("continuation selection differs from missing/failed inventory")
    current=console_records((retry/"ctest.log").read_text(errors="replace"),inventory,expected)
    junit=retry/"ctest.xml"
    summary=retry/"summary.json"
    finished=False
    verified=False
    if junit.is_file() and summary.is_file():
        s=json.loads(summary.read_text())
        result=parse_junit(junit,set(expected))
        rows=result["tests"]
        terminal={r["test"]:r["status"] for r in rows}
        observed={r["test"]:("failed" if r["status"]=="timeout" else r["status"])
                  for r in current}
        if terminal!=observed:
            raise ValueError("continuation console and JUnit disagree")
        if any(s.get(k)!=result[k] for k in ("expected","recorded","passed","skipped","failed","missing")):
            raise ValueError("continuation summary and JUnit disagree")
        finished=not result["missing"]
        verified=finished and "error" not in s and s.get("ctest_status")==0
        current=[dict(r,evidence="junit") for r in rows]
    result=combine(inventory,original,current,junit_complete=finished,
                   continuation_verified=verified)
    result["source_hashes"]={"inventory":digest(inv),"artifact_manifest":digest(manifest),
        "original_console":digest(base/"ctest.log"),"continuation_config":digest(retry/"config.json")}
    if finished:result["source_hashes"]["continuation_junit"]=digest(junit)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,required=True)
    p.add_argument("--continuation",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=load(a.base,a.continuation)
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="tests"},indent=2))


if __name__=="__main__":
    main()
