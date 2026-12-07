#!/usr/bin/env python3
"""Summarize sm89_agentic_eval.py runs: per-arm task outcome and paired wall time.

Each run writes <output>/<mode>.jsonl with one row per task (wall_seconds, submitted, calls).
This reads a directory of arm directories (for example AB1-base, AB1-winner) and prints, per arm,
the submitted count and the wall-time total and median, then the per-task pair between the first
two arms found and their totals.

Usage: python bench/ops/sm89_agentic_summary.py <dir> [--arms base,winner]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path


def load(root: Path, arms: list[str]) -> dict[str, list[dict]]:
    rows: dict[str, list[dict]] = {}
    for path in sorted(root.glob("*/*.jsonl")):
        arm = path.parent.name.split("-", 1)[-1]
        if arms and arm not in arms:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            rows.setdefault(arm, []).append(record)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("--arms", default="base,winner")
    args = parser.parse_args(argv)
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    rows = load(Path(args.directory), arms)
    if not rows:
        print("no runs found", file=sys.stderr)
        return 1
    for arm in sorted(rows):
        items = rows[arm]
        wall = [item["wall_seconds"] for item in items]
        submitted = sum(1 for item in items if item.get("submitted"))
        calls = [len(item.get("calls", [])) for item in items]
        print(f"{arm:<8} tasks={len(items):2d} submitted={submitted:2d} "
              f"total={sum(wall):7.2f}s median={statistics.median(wall):6.2f}s calls={calls}")
        # Per-call engine timings: what the prompt side did and what decode did.
        steps = [timing for item in items for timing in item.get("usage", [])]
        prompted = [s["timings"] for s in steps if s.get("timings")]
        if prompted:
            prompt_n = sum(t.get("prompt_n", 0) for t in prompted)
            cache_n = sum(t.get("cache_n", 0) for t in prompted)
            cold = [t for t in prompted if t.get("cache_n", 0) == 0 and t.get("prompt_n", 0) > 0]
            warm = [t for t in prompted if t.get("cache_n", 0) > 0]
            cold_rate = statistics.median([t["prompt_per_second"] for t in cold]) if cold else 0.0
            warm_ms = statistics.median([t["prompt_ms"] for t in warm]) if warm else 0.0
            decode = [t["predicted_per_second"] for t in prompted if t.get("predicted_n", 0) > 1]
            accepted = sum(t.get("draft_n_accepted", 0) for t in prompted)
            drafted = sum(t.get("draft_n", 0) for t in prompted)
            served = prompt_n + cache_n
            print(f"         calls={len(prompted)} computed_tokens={prompt_n} "
                  f"cached={100.0 * cache_n / served if served else 0:.1f}% "
                  f"cold_prefill_median={cold_rate:7.1f} tok/s warm_prompt_median={warm_ms:6.1f} ms "
                  f"decode_median={statistics.median(decode) if decode else 0:6.1f} tok/s "
                  f"accepted={accepted}/{drafted}")
    if len(rows) >= 2:
        a, b = sorted(rows)[0], sorted(rows)[1]
        first = {item["task_id"]: item["wall_seconds"] for item in rows[a]}
        second = {item["task_id"]: item["wall_seconds"] for item in rows[b]}
        common = sorted(set(first) & set(second))
        print(f"paired {b} vs {a}:")
        for task in common:
            delta = 100.0 * (second[task] - first[task]) / first[task]
            print(f"  {task:<16} {first[task]:6.2f} -> {second[task]:6.2f}  {delta:+6.1f}%")
        if common:
            total_a = sum(first[t] for t in common)
            total_b = sum(second[t] for t in common)
            print(f"  {'total':<16} {total_a:6.2f} -> {total_b:6.2f}  "
                  f"{100.0 * (total_b - total_a) / total_a:+6.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
