"""Compare fixed 8 GiB and capped automatic Host cache on native Windows.

Use the same 512 MiB graph / 1664 MiB KV headroom candidate for both
arms. This compares a cache policy, not a kernel optimization. Report
host checkpoint readings rather than claiming a continuously sampled
host-memory minimum. No production launcher edits.
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys
from types import SimpleNamespace

from adaptive_replay import require_window
from fused_copy_replay import digest
from graph_budget_replay import (PROMPT, available_host_mib, compare,
                                 require_host_headroom, run_arm)

ARMS = ("fixed8", "auto12")
HOST_FLOOR = 4096
BOARD_FLOOR = 768


def policy_args(name, port):
    if name not in ARMS:
        raise ValueError("unknown host-cache policy")
    return SimpleNamespace(port=port, candidate_headroom=1664,
                           host_mib=8192 if name == "fixed8" else 12288,
                           auto_host_cap_mib=None if name == "fixed8" else 12288)


def screen(control, candidate):
    result = compare(control, candidate)
    if not result["qualified"]:
        return result | {"screen_pass": False}
    same_work = (result["physical_kv_delta"] == 0
                 and control["coding"]["sums"] == candidate["coding"]["sums"]
                 and control["coding"]["requests"] == candidate["coding"]["requests"]
                 and all(a["computed_prefill_tokens"] == b["computed_prefill_tokens"]
                         and a["prefix_cache_hit_tokens"] == b["prefix_cache_hit_tokens"]
                         for a, b in zip(control["near_limit"], candidate["near_limit"])))
    host_ok = all(len(a["host_available_checkpoints_mib"]) == 5
                  and min(a["host_available_checkpoints_mib"]) >= HOST_FLOOR
                  for a in (control, candidate))
    board_ok = all(a["minimum_board_free_mib"] is not None
                   and a["minimum_board_free_mib"] >= BOARD_FLOOR
                   and a["startup"]["within_allowance"] for a in (control, candidate))
    budget_ok = (control["resolved_host_mib"] == 8192
                 and 0 < candidate["resolved_host_mib"] <= 12288)
    time_ok = (result["coding_wall_change_pct"] <= 2
               and max(result["near_limit_wall_change_pct"]) <= 2)
    return result | {"matched_work": same_work, "host_checkpoint_pass": host_ok,
                     "board_headroom_pass": board_ok, "budget_pass": budget_ok,
                     "screen_pass": bool(same_work and host_ok and board_ok
                                         and budget_ok and time_ok)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18189)
    parser.add_argument("--pairs", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    if sys.platform != "win32" or not 1024 <= args.port <= 65535:
        parser.error("native Windows and an isolated unprivileged port required")
    root = Path(__file__).resolve().parents[2]
    cfg = json.loads(args.launcher.resolve(strict=True).read_text(encoding="utf-8-sig"))
    ref = args.reference.resolve(strict=True)
    exe = Path(cfg["Executable"]).resolve(strict=True)
    dll = exe.parent / "backends/cuda13"
    corpus = [int(x) for x in (root / "bench/fixtures/bench_corpus.ids").read_text().split()]
    if len(corpus) < 16:
        raise ValueError("token corpus too short")
    a = [corpus[i % len(corpus)] for i in range(PROMPT)]
    b = a[:65536] + [corpus[(i + 17) % len(corpus)] for i in range(65536, PROMPT)]
    require_window(args.port)
    require_host_headroom(available_host_mib(), 12288)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "config.json").write_text(json.dumps({
        "launcher_sha256": digest(args.launcher), "reference_sha256": digest(ref),
        "binary_sha256": {p.name: digest(p) for p in (exe, dll / "ninfer-runtime.dll",
                                                      dll / "ninfer_kernels.dll")},
        "prompt_hashes": [hashlib.sha256(json.dumps(t).encode()).hexdigest() for t in (a, b)],
        "pairs": args.pairs, "graph_mib": 512, "kv_headroom_mib": 1664,
        "host_policies": {"fixed8": 8192, "auto12": {"max_mib": 12288, "reserve_mib": 6144}},
        "host_checkpoint_floor_mib": HOST_FLOOR, "board_floor_mib": BOARD_FLOOR,
    }, indent=2))
    rows = []
    for rep in range(args.pairs):
        row = {"rep": rep, "arms": {}}
        rows.append(row)
        try:
            for name in (ARMS if rep % 2 == 0 else ARMS[::-1]):
                print(rep, name, flush=True)
                arm_args = policy_args(name, args.port)
                require_host_headroom(available_host_mib(), arm_args.host_mib)
                arm = run_arm(root, cfg, out / f"{rep}-{name}", ref,
                              (a, b), arm_args, 512, 700000 + rep * 10000)
                row["arms"][name] = arm
                print(json.dumps({"name": name, "resolved_host_mib": arm["resolved_host_mib"],
                                  "physical_kv": arm["startup"]["kv_capacity"],
                                  "min_host_checkpoint_mib": min(arm["host_available_checkpoints_mib"]),
                                  "min_board_free_mib": arm["minimum_board_free_mib"],
                                  "coding_wall_s": arm["coding"]["wall_s"]}), flush=True)
            row.update(screen(row["arms"]["fixed8"], row["arms"]["auto12"]))
        except (RuntimeError, ValueError, OSError) as exc:
            row["error"] = str(exc)
            row["screen_pass"] = False
            print("screen aborted:", str(exc), flush=True)
            break
        finally:
            (out / "pairs.json").write_text(json.dumps(rows, indent=2))
    valid = [r for r in rows if r.get("qualified")]
    summary = {"valid_pairs": len(valid), "expected_pairs": args.pairs,
               "screen_pass_pairs": sum(bool(r.get("screen_pass")) for r in rows),
               "median_coding_wall_change_pct": statistics.median(
                   r["coding_wall_change_pct"] for r in valid) if valid else None}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary, flush=True)
    return 0 if summary["screen_pass_pairs"] == args.pairs else 1


if __name__ == "__main__":
    raise SystemExit(main())
