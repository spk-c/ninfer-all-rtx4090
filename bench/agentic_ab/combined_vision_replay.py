"""Compare frozen RC2 and development build at fixed 196K with vision overlay."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys

from graph_budget_vision import run
from graph_budget_replay import PROMPT, OUTPUT, available_host_mib, require_host_headroom
from roadmap_build_replay import binary_manifest
from adaptive_replay import require_window

HOST_MIB=8192
FLOOR=768


def qualify_arm(row, expected_hash=None):
    """Functional evidence for one build, even when its comparator fails."""
    text=row.get("text",[])
    images=row.get("images",[])
    complete=len(text)==2 and len(images)==3 and "http_error" not in row
    hashes=[item.get("output_sha256") for item in text]
    identity=bool(complete and hashes[0] and hashes[0]==hashes[1] and
                  (expected_hash is None or hashes[0]==expected_hash))
    counts=complete and all(item.get("prompt_tokens")==PROMPT and
                            item.get("output_tokens")==OUTPUT for item in text)
    media=complete and all(item.get("correct") is True and item.get("finish")=="stop" and
                          item.get("vision_overlay",{}).get("windows",0)>0
                          for item in images)
    reserve=row.get("minimum_board_free_mib")
    safe=reserve is not None and math.isfinite(reserve) and reserve>=FLOOR and not row.get("fatal_diagnostics")
    capacity=row.get("startup",{}).get("kv_capacity")==PROMPT+OUTPUT
    reused=text[1].get("cached_tokens",0) if len(text)==2 else 0
    return {"complete":complete,"token_identity":identity,"token_counts_match":counts,
            "vision_pass":media,"safety_pass":safe,"capacity_match":capacity,
            "reused_tokens":reused,"reuse_fraction":reused/PROMPT,
            "pass":bool(row.get("pass") and complete and identity and counts and
                        media and safe and capacity and reused>0)}


def qualify(a,b):
    if any("http_error" in r for r in (a,b)):
        return {"functional_pass":False, "matched_text":False,
                "matched_vision":False, "same_capacity":all(
                    r["startup"]["kv_capacity"]==PROMPT+OUTPUT for r in (a,b)),
                "http_errors":{name:r["http_error"] for name,r in
                               (("control",a),("candidate",b)) if "http_error" in r}}
    if any(len(r["text"])!=2 or len(r["images"])!=3 for r in (a,b)):
        raise ValueError("incomplete text/vision coverage")
    matched_text=all(all(x[k]==y[k] for k in ("output_sha256","prompt_tokens","output_tokens"))
                     for x,y in zip(a["text"],b["text"]))
    matched_vision=all(x["content"]==y["content"] and x["usage"]==y["usage"]
                       for x,y in zip(a["images"],b["images"]))
    same_capacity=all(r["startup"]["kv_capacity"]==PROMPT+OUTPUT for r in (a,b))
    safety=all(r["minimum_board_free_mib"] is not None and
               math.isfinite(r["minimum_board_free_mib"]) and
               r["minimum_board_free_mib"]>=FLOOR and
               not r["fatal_diagnostics"] for r in (a,b))
    return {"matched_text":matched_text,"matched_vision":matched_vision,
            "same_capacity":same_capacity,"safety_pass":safety,
            "functional_pass":bool(a["pass"] and b["pass"] and matched_text and
                                   matched_vision and same_capacity and safety)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--launcher",type=Path,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--pairs",type=int,choices=(1,2),default=2)
    p.add_argument("--candidate-first",action="store_true")
    p.add_argument("--candidate-only",action="store_true",
                   help="repeat functional qualification without the known-failing comparator")
    p.add_argument("--expected-output-sha256",
                   help="cold output hash from the same frozen fixture")
    p.add_argument("--port",type=int,default=18189)
    a=p.parse_args()
    if sys.platform!="win32" or not 1024<=a.port<=65535:
        p.error("native Windows and unprivileged loopback port required")
    if a.candidate_only and (not a.expected_output_sha256 or
            len(a.expected_output_sha256)!=64 or
            any(c not in "0123456789abcdef" for c in a.expected_output_sha256)):
        p.error("candidate-only requires a frozen 64-character lowercase output hash")
    root=Path(__file__).resolve().parents[2]
    cfg=json.loads(a.launcher.read_text(encoding="utf-8-sig"))
    binaries={"control":Path(cfg["Executable"]).resolve(strict=True),
              "candidate":a.candidate.resolve(strict=True)}
    if binaries["control"]==binaries["candidate"]:
        p.error("distinct binaries required")
    manifests={k:binary_manifest(v) for k,v in binaries.items()}
    if manifests["control"]==manifests["candidate"]:
        p.error("identical binaries")
    a.host_mib=HOST_MIB
    a.candidate_headroom=None
    corpus=[int(x) for x in (root/"bench/fixtures/bench_corpus.ids").read_text().split()]
    tokens=[corpus[i%len(corpus)] for i in range(PROMPT)]
    env={k:v for k,v in os.environ.items() if not k.startswith(
        ("NINFER_EXPERIMENTAL_","NINFER_PROMPT_","NINFER_SHARED_PREFILL_","NINFER_HYBRID_"))}
    env["NINFER_KV_COPY_TRACE"]="0"
    out=a.out.resolve()
    require_window(a.port)
    require_host_headroom(available_host_mib(),HOST_MIB)
    out.mkdir(parents=True,exist_ok=False)
    (out/"config.json").write_text(json.dumps({
        "executables":{k:str(v) for k,v in binaries.items()},"sha256":manifests,
        "launcher_sha256":hashlib.sha256(a.launcher.read_bytes()).hexdigest(),
        "prompt_sha256":hashlib.sha256(json.dumps(tokens).encode()).hexdigest(),
        "physical_kv":PROMPT+OUTPUT,"host_mib":HOST_MIB,"pairs":a.pairs,
        "board_floor_mib":FLOOR,"candidate_first":a.candidate_first,
        "candidate_only":a.candidate_only,"expected_output_sha256":a.expected_output_sha256},indent=2))
    rows=[]
    for rep in range(a.pairs):
        row={"rep":rep,"arms":{}}
        rows.append(row)
        try:
            order=(("candidate",) if a.candidate_only else
                   ("candidate","control") if bool(rep%2)^a.candidate_first
                   else ("control","candidate"))
            for name in order:
                require_host_headroom(available_host_mib(),HOST_MIB)
                if binary_manifest(binaries[name])!=manifests[name]:
                    raise RuntimeError("binary changed during screen")
                print(rep,name,flush=True)
                row["arms"][name]=run(cfg|{"Executable":str(binaries[name])},
                    out/f"{rep}-{name}",a,tokens,0,700000+rep*10000,
                    fixed_capacity=True,server_env=env)
                row.setdefault("arm_qualification",{})[name]=qualify_arm(
                    row["arms"][name],a.expected_output_sha256)
                (out/"pairs.json").write_text(json.dumps(rows,indent=2))
            if a.candidate_only:
                row["functional_pass"]=row["arm_qualification"]["candidate"]["pass"]
            else:
                row.update(qualify(row["arms"]["control"],row["arms"]["candidate"]))
        except (RuntimeError,ValueError,OSError) as exc:
            row["error"]=str(exc)
            print(row["error"],flush=True)
            break
        finally:
            (out/"pairs.json").write_text(json.dumps(rows,indent=2))
    summary={"expected_pairs":a.pairs,"functional_pairs":sum(bool(r.get("functional_pass")) for r in rows),
             "candidate_only":a.candidate_only,
             "candidate_passes":sum(bool(r.get("arm_qualification",{}).get("candidate",{}).get("pass")) for r in rows)}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(summary,flush=True)
    return 0 if summary["functional_pairs"]==a.pairs else 1


if __name__=="__main__":
    raise SystemExit(main())
