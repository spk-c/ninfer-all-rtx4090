#!/usr/bin/env python3
"""Summarize paired base/all arms of the SM89 combined profile runner.

Reads the per-arm <tag>-<length>.json files written by bench/ops/sm89_combined_profile.ps1 and
reports per length: each arm's prefill/decode rate, the paired delta within a round (same round
tag, so the two arms ran back to back), medians over rounds, and whether the generated text and
draft counts matched.

Usage: python bench/ops/sm89_profile_pairs.py <dir> [--arms base,all]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def load(directory: Path, arms: list[str]) -> dict:
    cells: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for path in sorted(directory.glob("*.json")):
        name = path.name
        if "-warm" in name or "-quality-" in name:
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict) or "response" not in record:
            continue
        mode = record.get("mode")
        if mode not in arms:
            continue
        tokens = record.get("requested_prompt_tokens")
        if not isinstance(tokens, int):
            continue
        timings = record["response"].get("timings", {})
        cells[(mode, tokens)].append({
            "file": name,
            "round": name.split("-")[0],
            "prefill": timings.get("prompt_per_second"),
            "decode": timings.get("predicted_per_second"),
            "accepted": timings.get("draft_n_accepted"),
            "drafted": timings.get("draft_n"),
            "text": record["response"].get("content", "")[:0] or record["response"].get("content"),
        })
    return cells


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("--arms", default="base,all")
    args = parser.parse_args(argv)
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    cells = load(Path(args.directory), arms)
    if not cells:
        print("no arm records found", file=sys.stderr)
        return 1

    lengths = sorted({tokens for (_, tokens) in cells})
    for tokens in lengths:
        print(f"=== prompt {tokens} tokens")
        per_arm = {}
        for arm in arms:
            rows = cells.get((arm, tokens), [])
            if not rows:
                continue
            prefill = [r["prefill"] for r in rows if r["prefill"]]
            decode = [r["decode"] for r in rows if r["decode"]]
            texts = {r["text"] for r in rows}
            drafts = sorted({(r["accepted"], r["drafted"]) for r in rows})
            per_arm[arm] = prefill
            print(f"  {arm:<5} n={len(rows)} prefill median {statistics.median(prefill):8.1f} "
                  f"[{min(prefill):8.1f}, {max(prefill):8.1f}]  decode median "
                  f"{statistics.median(decode):6.1f}  drafts {drafts}  "
                  f"identical_text={len(texts) == 1}")
        if all(arm in per_arm for arm in arms):
            base = per_arm[arms[0]]
            other = per_arm[arms[-1]]
            pairs = []
            for index in range(min(len(base), len(other))):
                pairs.append(100.0 * (other[index] - base[index]) / base[index])
            if pairs:
                print(f"  paired {arms[-1]} vs {arms[0]}: " +
                      ", ".join(f"{value:+.2f}%" for value in pairs) +
                      f"  median {statistics.median(pairs):+.2f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
