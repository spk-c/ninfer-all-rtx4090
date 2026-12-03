#!/usr/bin/env python3
"""Counterbalanced fixed-K7 scored replay of host-cache budgets on native Windows.

Reuse the matched-capacity driver: startup must prove the requested budget and
KV capacity; every scored task and client/server join must pass. The host budget
is the only experimental variable. This is a bounded workload, not an eviction
stress or a full Qwen Code session.
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys

from adaptive_replay import TASKS, arm_arguments, compare_pair, require_window, run_arm

BUDGETS = (8192, 12288, 24576)


def order_for(rep):
    offset = rep % len(BUDGETS)
    return list(BUDGETS[offset:] + BUDGETS[:offset])


def reduce_round(row):
    arms = row["arms"]
    result = {}
    if set(arms) != set(map(str, BUDGETS)):
        return {"qualification_failed": True}
    baseline = arms[str(BUDGETS[-1])]
    for budget in BUDGETS:
        arm = arms[str(budget)]
        if (arm["host_cache_mib"] != budget or
                arm["applied_draft_policy"] != "fixed"):
            return {"configuration_mismatch": True}
        comparison = compare_pair(baseline, arm)
        if "wall_change_pct" not in comparison:
            return comparison
        result[str(budget)] = comparison["wall_change_pct"]
    return {"wall_change_pct_vs_24g": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--kv-capacity", type=int, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--rounds", type=int, default=3, choices=(1, 3))
    args = parser.parse_args()
    if sys.platform != "win32" or not 1024 <= args.port <= 65535:
        parser.error("requires native Windows and an isolated unprivileged port")
    launcher = args.launcher.resolve(strict=True)
    cfg = json.loads(launcher.read_text(encoding="utf-8-sig"))
    ref = args.reference.resolve(strict=True)
    root = Path(__file__).resolve().parents[2]
    out = args.out.resolve()
    arm_arguments(cfg["Arguments"], adaptive=False, host_mib=BUDGETS[-1],
                  kv_capacity=args.kv_capacity, port=args.port, journal=out / "unused.jsonl")
    require_window(args.port)
    out.mkdir(parents=True, exist_ok=False)
    (out / "config.json").write_text(json.dumps({
        "launcher_sha256": hashlib.sha256(launcher.read_bytes()).hexdigest(),
        "reference_sha256": hashlib.sha256(ref.read_bytes()).hexdigest(),
        "budgets_mib": BUDGETS, "kv_capacity": args.kv_capacity,
        "rounds": args.rounds, "port": args.port, "tasks": TASKS,
    }, indent=2), encoding="utf-8")
    rows = []
    for rep in range(args.rounds):
        order = order_for(rep)
        seed = 42 + rep * 10000
        row = {"rep": rep, "order": order, "seed": seed, "arms": {}}
        rows.append(row)
        try:
            for budget in order:
                print(f"{rep}: fixed host-cache {budget} MiB", flush=True)
                arm = run_arm(root, cfg, out / f"{rep}-{budget}", ref, False, budget,
                              args.kv_capacity, args.port, seed)
                arm["host_cache_mib"] = budget
                row["arms"][str(budget)] = arm
                print(json.dumps(arm), flush=True)
            row.update(reduce_round(row))
        finally:
            (out / "rounds.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    valid = [row["wall_change_pct_vs_24g"] for row in rows
             if "wall_change_pct_vs_24g" in row]
    summary = {"valid_rounds": len(valid), "expected_rounds": args.rounds,
               "median_paired_wall_change_pct_vs_24g": {
                   str(b): statistics.median(r[str(b)] for r in valid) if valid else None
                   for b in BUDGETS}}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary), flush=True)
    return 0 if len(valid) == args.rounds else 1


if __name__ == "__main__":
    raise SystemExit(main())
