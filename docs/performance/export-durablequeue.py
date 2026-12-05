"""Export sanitized numerical evidence from two NInfer request logs (stdlib only).

Usage: python export-durablequeue.py DEVICE.jsonl HYBRID.jsonl OUTPUT.json
Does not export raw prompts, responses, absolute paths, IDs, or user memories.
"""
import collections
import hashlib
import json
from pathlib import Path
import sys


def summarize(path):
    raw = Path(path).read_bytes()
    events = [json.loads(line) for line in raw.decode("utf-8-sig").splitlines()]
    starts = [e for e in events if e["event"] == "server_start"]
    assert len(starts) == 1
    server = starts[0]
    assert all(e["server_instance_id"] == server["server_instance_id"] for e in events)
    requests = [e for e in events if e["event"] == "request_start"]
    done = [e for e in events if e["event"] == "request_done"]
    assert len(requests) == len(done)
    assert {e["request"]["request_id"] for e in requests} == {e["request"]["request_id"] for e in done}
    base = min(e["timestamp_unix_ms"] for e in requests)
    result_keys = ("prompt_tokens", "completion_tokens", "model_thinking_tokens",
                   "computed_prefill_tokens", "prefix_cache_hit_tokens", "tool_call_count")
    spec_keys = ("drafted_tokens", "accepted_tokens", "ngram_drafted_tokens",
                 "ngram_accepted_tokens", "rounds", "ngram_rounds", "fallback_steps")
    rows = []
    for e in done:
        rows.append({
            "request": len(rows) + 1,
            "elapsed_end_ms": e["timestamp_unix_ms"] - base,
            "reasoning_effort": e["request"]["requested_reasoning_effort"],
            "finish_reason": e["result"]["finish_reason"],
            **{k: e["result"][k] for k in result_keys},
            **{k: e["speculative"][k] for k in spec_keys},
            **{k + "_seconds": e["timings_seconds"][k] for k in ("decode", "prefill", "total", "ttft")},
        })
    totals = {k: sum(row[k] for row in rows) for k in (*result_keys, *spec_keys,
               "decode_seconds", "prefill_seconds", "total_seconds", "ttft_seconds")}
    summary = {
        "requests": len(rows), **totals,
        "elapsed_seconds": max(row["elapsed_end_ms"] for row in rows)/1000,
        "decode_tok_s": totals["completion_tokens"]/totals["decode_seconds"],
        "prefill_tok_s": totals["computed_prefill_tokens"]/totals["prefill_seconds"],
        "prefix_cache_ratio": totals["prefix_cache_hit_tokens"]/totals["prompt_tokens"],
        "speculative_acceptance": totals["accepted_tokens"]/totals["drafted_tokens"],
        "lookup_acceptance": totals["ngram_accepted_tokens"]/totals["ngram_drafted_tokens"],
        "max_prompt_tokens": max(row["prompt_tokens"] for row in rows),
        "free_startup_mib": server["memory"]["available_after_startup_bytes"]/1048576,
        "engine_recoveries": max(e.get("engine_recoveries", 0) for e in events),
        "finish_reasons": dict(collections.Counter(row["finish_reason"] for row in rows)),
    }
    return {"source_log_sha256": hashlib.sha256(raw).hexdigest(),
            "version": server["version"], "summary": summary, "requests": rows}


if __name__ == "__main__":
    report = {"date": "2026-12-05", "type": "observational case study, not controlled A/B",
              "gpu_resident": summarize(sys.argv[1]), "hybrid": summarize(sys.argv[2])}
    Path(sys.argv[3]).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k]["summary"] for k in ("gpu_resident", "hybrid")}, indent=2))
