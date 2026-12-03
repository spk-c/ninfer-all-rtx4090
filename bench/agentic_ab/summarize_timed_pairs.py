"""Summarize counterordered timed qualification without treating pending runs as passes.

All three pairs must use the same frozen binaries, launcher, reference and
resource policy. Observable work equality is not proof of token identity.
Keep functional qualification separate from the roadmap performance target.
"""
import argparse
import json
import math
from pathlib import Path
import statistics

from analyze_timed_common_work import compare

CONFIG_KEYS=("sha256","launcher_sha256","reference_sha256","duration_seconds",
             "host_mib","physical_kv","task_order","board_floor_mib",
             "experimental_flags","prefill_align","repeated_fixture")
EXPECTED=3


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def summarize(pairs):
    """pairs is a list of (config, verdict, common-work analysis) triples.

    A missing or unfinished verdict is recorded as pending, never successful.
    Completed failures are retained even when there is no common-work report.
    """
    if not pairs or len(pairs)>EXPECTED:
        raise ValueError("expected one to three planned pairs")
    rows=[]
    seen=set()
    reference=pairs[0][0]
    for config,verdict,work in pairs:
        rep=config["rep"]
        if type(rep) is not int or rep not in range(EXPECTED) or rep in seen:
            raise ValueError("invalid or duplicate pair index")
        seen.add(rep)
        if any(config[key]!=reference[key] for key in CONFIG_KEYS):
            raise ValueError("frozen configuration or artifact mismatch")
        if config["duration_seconds"]!=900:
            raise ValueError("not a 900-second qualification")
        order=["control","candidate"] if rep%2==0 else ["candidate","control"]
        if config["order"]!=order or config["seed"]!=42+(rep+1)*10000:
            raise ValueError("invalid counterordered schedule")
        row={"rep":rep,"order":order}
        rows.append(row)
        if verdict is None:
            row["status"]="pending"
            continue
        if verdict.get("rep")!=rep:
            raise ValueError("verdict pair index mismatch")
        if "functional_pass" not in verdict:
            row["status"]="failed" if "error" in verdict else "pending"
            row["error"]=verdict.get("error")
            continue
        if not verdict["functional_pass"]:
            row["status"]="failed"
            row["error"]=verdict.get("error")
            continue
        if work is None:
            raise ValueError("functional pair missing common-work evidence")
        a,b=(verdict["arms"][k] for k in ("control","candidate"))
        if a["settings"]!=b["settings"] or a["engine_comparison"]!=b["engine_comparison"]:
            raise ValueError("arm configuration mismatch")
        for arm in (a,b):
            if (not arm["full_window"] or arm["duration_seconds"]!=900 or
                arm["correct_total"]!=arm["started_tasks"] or
                arm["requests"]!=arm["completed_requests"] or arm["replay_status"]!=0 or
                arm["metrics_status"]!=0 or arm["fatal_diagnostics"] or
                not math.isfinite(arm["minimum_board_free_mib"]) or
                arm["minimum_board_free_mib"]<config["board_floor_mib"]):
                raise ValueError("inconsistent functional verdict")
        counts=[arm["completed_within_window"] for arm in (a,b)]
        if any(type(n) is not int or n<=0 for n in counts):
            raise ValueError("invalid completed-task counts")
        if counts!=[verdict["control_tasks"],verdict["candidate_tasks"]]:
            raise ValueError("task count disagrees with verdict")
        matched=work["observable_common_work_match"]
        wall=work["common_request_wall_change_pct"]
        if matched and (wall is None or not math.isfinite(wall)):
            raise ValueError("invalid matched-work wall delta")
        row.update(status="functional_pass",control_tasks=counts[0],
                   candidate_tasks=counts[1],tasks_change_pct=100*(counts[1]/counts[0]-1),
                   observable_common_work_match=matched,
                   common_request_wall_change_pct=wall,
                   common_requests=work["matched_request_seeds"],
                   minimum_board_free_mib={k:verdict["arms"][k]["minimum_board_free_mib"]
                                           for k in ("control","candidate")},
                   phase_totals=work.get("server_phase_totals",{}))
    rows.sort(key=lambda r:r["rep"])
    passed=[r for r in rows if r["status"]=="functional_pass"]
    matched=[r for r in passed if r["observable_common_work_match"]]
    median_tasks=statistics.median(r["tasks_change_pct"] for r in passed) if passed else None
    median_wall=statistics.median(r["common_request_wall_change_pct"] for r in matched) if matched else None
    full=len(passed)==EXPECTED
    regression_free=full and len(matched)==EXPECTED and all(
        r["common_request_wall_change_pct"]<=2 for r in matched)
    return {"expected_pairs":EXPECTED,"provided_pairs":len(rows),
            "functional_pairs":len(passed),"matched_observable_work_pairs":len(matched),
            "failed_pairs":sum(r["status"]=="failed" for r in rows),
            "pending_or_missing_pairs":EXPECTED-len(passed)-sum(r["status"]=="failed" for r in rows),
            "functional_gate":full,"no_common_work_regression_gate":regression_free,
            "median_tasks_change_pct":median_tasks,"median_common_request_wall_change_pct":median_wall,
            "five_percent_throughput_target_met":bool(regression_free and median_tasks>=5),
            "token_identity_proven":False,"release_approved":False,"pairs":rows}


def load_pair(directory):
    config=read_json(directory/"config.json")
    path=directory/"result.json"
    verdict=read_json(path) if path.is_file() else None
    work=None
    if verdict and verdict.get("functional_pass"):
        work=compare(*(read_json(directory/k/"metrics.json") for k in ("control","candidate")))
    return config,verdict,work


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pairs",nargs="+",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=summarize([load_pair(d) for d in a.pairs])
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="pairs"},indent=2))


if __name__=="__main__":
    main()
