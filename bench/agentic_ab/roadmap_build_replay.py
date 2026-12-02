"""Compare frozen RC2 against the combined development build, with experiments off.

Quality, workload identity and headroom are separate from elapsed-time comparison.
This is a fixed-capacity scored replay, not an installed-launcher or live CLI test.
"""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import statistics
import sys

from adaptive_replay import compare_pair, require_window, run_arm
from fused_copy_replay import digest, FATAL
from graph_budget_replay import available_host_mib, require_host_headroom

HOST_MIB = 8192
KV_CAPACITY = 196608
BOARD_FLOOR = 768


def board_min(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        values = [float(r["memory.free [MiB]"].strip().split()[0])
                  for r in csv.DictReader(f, skipinitialspace=True)]
    if not values or any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("invalid GPU monitor samples")
    return min(values)


def qualify(control, candidate):
    result = compare_pair(control, candidate)
    if "wall_change_pct" not in result:
        return result | {"screen_pass": False}
    work = (control["sums"] == candidate["sums"] and
            control["requests"] == candidate["requests"])
    safety = all(not arm["fatal_diagnostics"] and
                 arm["minimum_board_free_mib"] >= BOARD_FLOOR
                 for arm in (control, candidate))
    same_settings = control["settings"] == candidate["settings"]
    return result | {"matched_work": work, "safety_pass": safety,
                     "settings_match": same_settings,
                     "screen_pass": bool(work and safety and same_settings and
                                         result["wall_change_pct"] <= 2)}


def binary_manifest(exe):
    dll = exe.parent / "backends/cuda13"
    return {str(p.name): digest(p) for p in (exe, dll / "ninfer-runtime.dll",
                                           dll / "ninfer_kernels.dll")}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--launcher", type=Path, required=True)
    p.add_argument("--candidate", type=Path, required=True)
    p.add_argument("--control", type=Path,
                   help="explicit frozen reference executable instead of launcher default")
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--pairs", type=int, default=3, choices=(1, 2, 3, 5))
    p.add_argument("--port", type=int, default=18189)
    args = p.parse_args()
    if sys.platform != "win32" or not 1024 <= args.port <= 65535:
        p.error("native Windows and unprivileged loopback port required")
    root = Path(__file__).resolve().parents[2]
    cfg = json.loads(args.launcher.read_text(encoding="utf-8-sig"))
    binaries = {"control": (args.control or Path(cfg["Executable"])).resolve(strict=True),
                "candidate": args.candidate.resolve(strict=True)}
    if binaries["candidate"] != (root / "build/roadmap-sm89/portable/ninfer-serve.exe").resolve():
        p.error("candidate must be the isolated development build")
    if binaries["control"] == binaries["candidate"]:
        p.error("control and candidate must differ")
    manifests = {k: binary_manifest(v) for k, v in binaries.items()}
    if manifests["control"] == manifests["candidate"]:
        p.error("identical binaries")
    ref = args.reference.resolve(strict=True)
    require_window(args.port)
    require_host_headroom(available_host_mib(), HOST_MIB)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "config.json").write_text(json.dumps({
        "executables": {k:str(v) for k,v in binaries.items()},
        "sha256": manifests, "launcher_sha256": digest(args.launcher),
        "reference_sha256": digest(ref), "host_mib": HOST_MIB,
        "physical_kv": KV_CAPACITY, "pairs": args.pairs,
        "board_floor_mib": BOARD_FLOOR, "experimental_flags": "off",
    }, indent=2))
    env = {k:"0" for k in os.environ if k.startswith(
        ("NINFER_EXPERIMENTAL_", "NINFER_SHARED_PREFILL_DIAGNOSTIC_"))}
    env.update({"NINFER_EXPERIMENTAL_KV_COPY_SM89":"0",
                "NINFER_EXPERIMENTAL_SHARED_PREFILL_ARITHMETIC":"0",
                "NINFER_KV_COPY_TRACE":"0",
                "NINFER_SHARED_PREFILL_TRACE":"",
                "NINFER_SHARED_PREFILL_ATTENTION_TRACE":""})
    rows = []
    for rep in range(args.pairs):
        row = {"rep":rep,"arms":{}}
        rows.append(row)
        try:
            order = ("control","candidate") if rep%2==0 else ("candidate","control")
            for name in order:
                require_host_headroom(available_host_mib(), HOST_MIB)
                if binary_manifest(binaries[name]) != manifests[name]:
                    raise RuntimeError("binary changed during qualification")
                directory = out / f"{rep}-{name}"
                print(rep,name,flush=True)
                arm = run_arm(root,cfg | {"Executable":str(binaries[name])},
                              directory,ref,False,HOST_MIB,KV_CAPACITY,args.port,
                              42+(rep+1)*10000,server_env=env,startup_min_free_mib=BOARD_FLOOR)
                log = (directory/"server.log").read_text(encoding="utf-8",errors="replace")
                with (directory/"journal.jsonl").open(encoding="utf-8") as f:
                    start=json.loads(next(f))
                arm.update({"version":start["version"],
                            "fatal_diagnostics":[s for s in FATAL if s in log.lower()],
                            "minimum_board_free_mib":board_min(directory/"gpu.csv"),
                            "settings":{k:start["engine"][k] for k in (
                                "fast_prefill_kernel","prefill_a8","mlp_a8_decode",
                                "proposal_head","vision","prefix_reuse","context_cache",
                                "ngram_native_sessions","structured_output")},
                            "sampling_defaults":start["sampling_defaults"],
                            "host_available_after_mib":available_host_mib()})
                arm["settings"]["sampling_defaults"]=arm["sampling_defaults"]
                row["arms"][name]=arm
                print(json.dumps({k:arm[k] for k in ("version","wall_s","correct_tasks",
                    "requests","minimum_board_free_mib","fatal_diagnostics")}),flush=True)
            row.update(qualify(row["arms"]["control"],row["arms"]["candidate"]))
        except (RuntimeError, ValueError, OSError) as exc:
            row["error"]=str(exc)
            print("aborted:",str(exc),flush=True)
            break
        finally:
            (out/"pairs.json").write_text(json.dumps(rows,indent=2))
    valid=[r for r in rows if "wall_change_pct" in r]
    matched=[r for r in valid if r["matched_work"] and r["settings_match"] and r["safety_pass"]]
    summary={"expected_pairs":args.pairs,"functional_pairs":len(valid),
             "matched_safe_pairs":len(matched),
             "screen_pass_pairs":sum(bool(r.get("screen_pass")) for r in rows),
             "median_all_wall_change_pct":statistics.median(r["wall_change_pct"] for r in valid) if valid else None,
             "median_matched_wall_change_pct":statistics.median(r["wall_change_pct"] for r in matched) if matched else None}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(summary,flush=True)
    return 0 if summary["screen_pass_pairs"]==args.pairs else 1


if __name__=="__main__":
    raise SystemExit(main())
