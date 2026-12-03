"""Compare the common task prefix of a completed timed scored replay.

The raw input/output hashes include random OpenAI tool-call IDs. Matching
observable work counters and tool outcomes are stronger evidence than equal
task counts alone, but cannot prove identical generated token IDs. Never
drop hash-mismatch requests from the common-work denominator.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

TASK_FIELDS=("task","seed","correct","expressions","reads","tested","tool_events")
WORK_FIELDS=("usage","completion_tokens","model_thinking_tokens",
             "computed_prefill_tokens","prefix_cache_hit_tokens",
             "drafted_tokens","accepted_tokens","restored_host_bytes",
             "engine_decode_rounds","finish","tool_calls","content_chars",
             "reasoning_chars","tool_argument_chars")
COUNTER_FIELDS=WORK_FIELDS[1:9]


def index_requests(metrics):
    rows=metrics["request_rows"]
    result={r["seed"]:r for r in rows}
    if len(rows)!=len(result) or len(rows)!=metrics["requests"]:
        raise ValueError("duplicate or missing request rows")
    if any(r["status"]!="ok" or r["server_event"]!="request_done" for r in rows):
        raise ValueError("incomplete request evidence")
    if metrics["completed_requests"]!=len(rows):
        raise ValueError("incomplete request count")
    return result


PHASES=("prepare","prefill","decode","vision","total","ttft")


def phase_totals(ca,cb,keys,first_seed):
    """Report server journal timings for the exact common request set."""
    if not keys:
        return {}
    if not any("server_timings_s" in r[k] for r in (ca,cb) for k in keys):
        return {}
    groups={"all":keys,"first_cycle":[k for k in keys if k<first_seed+93],
            "repeated_cycles":[k for k in keys if k>=first_seed+93]}
    output={}
    for group,selected in groups.items():
        totals={}
        for phase in PHASES:
            values=[]
            for arm in (ca,cb):
                samples=[arm[k].get("server_timings_s",{}).get(phase) for k in selected]
                if any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in samples):
                    raise ValueError(f"missing or invalid server timing: {phase}")
                values.append(math.fsum(samples))
            totals[phase]={"control_s":values[0],"candidate_s":values[1],
                           "change_pct":100*(values[1]/values[0]-1) if values[0]>0 else None}
        output[group]={"requests":len(selected),"phases":totals}
    return output


def compare(control,candidate):
    """Match the common prefix of *all* started tasks, including the last overrun."""
    a,b=control["task_scores"],candidate["task_scores"]
    ca,cb=index_requests(control),index_requests(candidate)
    n=min(len(a),len(b))
    if not n:
        raise ValueError("no common tasks")
    keys=[]
    task_matches=0
    schedule_mismatches=[]
    action_mismatches=[]
    for i,(x,y) in enumerate(zip(a[:n],b[:n])):
        if x["task"]!=y["task"] or x["seed"]!=y["seed"]:
            raise ValueError("task schedule mismatch")
        if not x["correct"] or not y["correct"]:
            raise ValueError("common task failed scoring")
        for r in (x,y):
            if any(k not in r for k in TASK_FIELDS):
                raise ValueError("incomplete task scoring fields")
        if all(x[k]==y[k] for k in TASK_FIELDS):
            task_matches+=1
        else:
            action_mismatches.append(x["seed"])
        # The timed driver uses max_turns=10 and reserves 31 seeds per task.
        lo=x["seed"]
        sa=sorted(k for k in ca if lo<=k<lo+31)
        sb=sorted(k for k in cb if lo<=k<lo+31)
        if not sa or sa!=sb:
            schedule_mismatches.append(lo)
        else:
            keys.extend(sa)
    if len(set(keys))!=len(keys):
        raise ValueError("overlapping task seed ranges")
    counts=Counter()
    stage_counts=Counter()
    totals={k:[0,0] for k in COUNTER_FIELDS}
    wall=[0.0,0.0]
    for k in keys:
        x,y=ca[k],cb[k]
        if x["tag"]!=y["tag"] or x["cls"]!=y["cls"]:
            raise ValueError("request stage mismatch")
        for field in (*WORK_FIELDS,"input_sha256","output_sha256","wall_s"):
            if field not in x or field not in y:
                raise ValueError(f"missing request field {field}")
            if field.endswith("_sha256") and (not x[field] or not y[field]):
                raise ValueError("missing request digest")
        for field in (*WORK_FIELDS,"input_sha256","output_sha256"):
            counts[field]+=x[field]==y[field]
        matched=all(x[f]==y[f] for f in WORK_FIELDS)
        counts["all_work_fields"]+=matched
        stage_counts[(x["tag"],matched,x["input_sha256"]==y["input_sha256"],
                      x["output_sha256"]==y["output_sha256"])]+=1
        for field in COUNTER_FIELDS:
            for j,r in enumerate((x,y)):
                v=r[field]
                if v is None or type(v) is not int or v<0:
                    raise ValueError(f"invalid counter {field}")
                totals[field][j]+=v
        for j,r in enumerate((x,y)):
            v=r["wall_s"]
            if not math.isfinite(v) or v<0:
                raise ValueError("invalid request wall time")
            wall[j]+=v
    matched_work=bool(keys and not schedule_mismatches and task_matches==n and
                      counts["all_work_fields"]==len(keys))
    return {"common_started_tasks":n,"matching_task_scores_and_tools":task_matches,
            "schedule_mismatches":schedule_mismatches,"action_mismatches":action_mismatches,
            "matched_request_seeds":len(keys),"matching_fields":dict(counts),
            "observable_common_work_match":matched_work,
            "exact_raw_request_hashes":bool(matched_work and
                counts["input_sha256"]==counts["output_sha256"]==len(keys)),
            "common_counter_totals":{k:{"control":v[0],"candidate":v[1]}
                                     for k,v in totals.items()},
            "common_request_wall_s":{"control":wall[0],"candidate":wall[1]},
            "common_request_wall_change_pct":100*(wall[1]/wall[0]-1) if wall[0]>0 else None,
            "stage_counts":[{"stage":k[0],"work_match":k[1],"input_hash_match":k[2],
                             "output_hash_match":k[3],"requests":v}
                            for k,v in sorted(stage_counts.items())],
            "server_phase_totals":phase_totals(ca,cb,keys,a[0]["seed"]),
            "token_identity_proven":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pair",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    verdict=json.loads((a.pair/"result.json").read_text())
    if not verdict.get("functional_pass"):
        p.error("completed functional pair required")
    result=compare(*(json.loads((a.pair/name/"metrics.json").read_text())
                     for name in ("control","candidate")))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
