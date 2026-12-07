#!/usr/bin/env python3
"""Compare teacher-forced token logprobs of two SM89 arms at the same long prefix.

Reads the JSON written by the completion request (llama.cpp style, n_probs > 0) for each arm and
reports, per generated position: the sampled token, its logprob in each arm, the absolute delta,
and whether the top-k token sets agree. A kernel change that preserves the arithmetic should give
deltas at the bit level of the logits (rounding in the last bf16/f32 step), so the useful summary
is the distribution of deltas rather than a single number.

Usage: python bench/ops/sm89_logprob_delta.py <arm_a.json> <arm_b.json> [--top 40]
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys


def load(path: str) -> tuple[list[str], list[dict]]:
    """Token strings and their top-k logprob entries, from either response shape."""
    with open(path, encoding="utf-8", errors="replace") as handle:
        record = json.load(handle)
    tokens = record.get("tokens") or []
    probabilities = record.get("completion_probabilities") or []
    if tokens and probabilities:  # llama.cpp completion
        out = []
        for token, entry in zip(tokens, probabilities):
            out.append({"token": str(token), "logprob": entry["logprob"],
                        "top": entry.get("probs", [])})
        return [str(t) for t in tokens], out
    choices = record.get("choices") or []  # OpenAI chat
    if not choices:
        raise SystemExit(f"{path}: neither completion_probabilities nor choices")
    logprobs = (choices[0].get("logprobs") or {}).get("content") or []
    if not logprobs:
        raise SystemExit(f"{path}: choices[0] carries no token logprobs")
    tokens = [entry.get("token", "") for entry in logprobs]
    out = []
    for entry in logprobs:
        out.append({"token": entry.get("token", ""), "logprob": entry.get("logprob"),
                    "top": entry.get("top_logprobs", [])})
    return tokens, out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm_a")
    parser.add_argument("arm_b")
    parser.add_argument("--top", type=int, default=40, help="positions printed (default 40)")
    args = parser.parse_args(argv)

    tokens_a, probabilities_a = load(args.arm_a)
    tokens_b, probabilities_b = load(args.arm_b)
    if tokens_a != tokens_b:
        print("token streams differ: the arms generated different text", file=sys.stderr)
        return 2
    count = min(len(tokens_a), len(probabilities_a), len(probabilities_b))
    deltas: list[float] = []
    set_changes = 0
    rows = []
    for index in range(count):
        a = probabilities_a[index]
        b = probabilities_b[index]
        token = tokens_a[index]
        log_a = a["logprob"]
        log_b = b["logprob"]
        if log_a is None or log_b is None:
            rows.append((index, token, float("nan"), float("nan"), float("nan"), "missing"))
            continue
        delta = abs(log_a - log_b)
        deltas.append(delta)

        def names(entry: dict) -> set:
            return {str(e.get("token", e.get("id"))) for e in entry.get("top", [])}

        same = names(a) == names(b)
        if not same:
            set_changes += 1
        rows.append((index, token, log_a, log_b, delta, "same" if same else "topk-differs"))

    print(f"positions compared: {count}")
    if deltas:
        print(f"|delta logprob|: max {max(deltas):.3e}  mean {statistics.fmean(deltas):.3e}  "
              f"median {statistics.median(deltas):.3e}  nonzero {sum(1 for d in deltas if d):d}")
    print(f"top-k set differences: {set_changes}")
    print(f"{'position':>8} {'token':>12} {'logprob A':>12} {'logprob B':>12} {'delta':>10}  note")
    for index, token, log_a, log_b, delta, note in rows[: args.top]:
        print(f"{index:>8} {token:>12} {log_a:>12.6f} {log_b:>12.6f} {delta:>10.3e}  {note}")
    if count > args.top:
        print(f"... {count - args.top} more positions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
