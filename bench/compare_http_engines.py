"""Reproduce the limited HTTP pilot, or record a new per-engine run.

Run engines sequentially on a single GPU; use distinct outputs and alternate
engine startup order across repetitions. Do not equate HTTP tok/s with decode-only.
"""
import argparse
import hashlib
import json
import os
import statistics
import time
from pathlib import Path
from urllib.request import Request, urlopen

PROMPTS = [
    "Write a detailed explanation of why the sky appears blue, with three examples.",
    "List ten useful debugging techniques for a C++ application and explain each.",
    "Explain the differences between a GPU and a CPU in a detailed technical answer.",
]
WARMUP = "Explain a simple sorting algorithm in a few sentences."


def request(url, model, prompt, max_tokens, timeout, key):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "seed": 123, "max_tokens": max_tokens,
            "stream": False, "cache_prompt": False}
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    start = time.perf_counter()
    with urlopen(Request(url.rstrip("/") + "/chat/completions",
                         data=json.dumps(body).encode(), headers=headers),
                 timeout=timeout) as response:
        result = json.load(response)
    elapsed = time.perf_counter() - start
    usage = result.get("usage") or {}
    choice = result["choices"][0]
    message = choice["message"]
    tokens = usage.get("completion_tokens")
    if not isinstance(tokens, int) or tokens <= 0:
        raise ValueError("Missing or invalid completion token count")
    return {"wall_seconds": elapsed, "completion_tokens": tokens,
            "prompt_tokens": usage.get("prompt_tokens"),
            "prompt_tokens_details": usage.get("prompt_tokens_details"),
            "finish_reason": choice.get("finish_reason"),
            "output_sha256": hashlib.sha256(json.dumps(message, sort_keys=True,
                ensure_ascii=False).encode()).hexdigest()}


def summarize(rows):
    good = [row for row in rows if "error" not in row]
    wall = sum(row["wall_seconds"] for row in good)
    tokens = sum(row["completion_tokens"] for row in good)
    return {"requests": len(rows), "successful": len(good),
            "failed": len(rows) - len(good), "completion_tokens": tokens,
            "aggregate_http_tok_s": tokens / wall if wall else None,
            "mean_wall_seconds": statistics.mean(r["wall_seconds"] for r in good) if good else None,
            "all_reached_token_limit": all(r["finish_reason"] == "length" for r in good) and len(good) == len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Base URL ending in /v1")
    parser.add_argument("--model", default="compare")
    parser.add_argument("--engine", required=True, help="Version or immutable build revision")
    parser.add_argument("--metadata", required=True, type=Path, help="JSON with hardware, model hashes, flags, KV format")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--rounds", default=2, type=int)
    parser.add_argument("--max-tokens", default=128, type=int)
    parser.add_argument("--timeout", default=180, type=float)
    args = parser.parse_args()
    if args.rounds < 1 or args.max_tokens < 1:
        parser.error("rounds and max-tokens must be positive")
    if args.output.exists():
        parser.error("refusing to overwrite previous evidence")
    metadata = json.loads(args.metadata.read_text(encoding="utf-8"))
    key = os.environ.get("BENCH_API_KEY")
    request(args.url, args.model, WARMUP, args.max_tokens, args.timeout, key)
    rows = []
    for round_no in range(args.rounds):
        for i, prompt in enumerate(PROMPTS):
            row = {"round": round_no + 1, "prompt_id": i + 1}
            try:
                row.update(request(args.url, args.model, prompt, args.max_tokens, args.timeout, key))
            except Exception as exc:
                row["error"] = type(exc).__name__ + ": " + str(exc)
            rows.append(row)
    summary = summarize(rows)
    report = {"engine": args.engine, "model": args.model, "metadata": metadata,
              "prompts": PROMPTS, "warmup": WARMUP, "max_tokens": args.max_tokens,
              "rows": rows, "summary": summary}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
    print(json.dumps(summary, indent=2))
    return int(summary["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
