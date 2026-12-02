#!/usr/bin/env python3
"""Join scored coding replay streams with a dedicated NInfer server journal."""

import argparse
import json
import math
from pathlib import Path
import statistics


def read_jsonl(path):
    with path.open(encoding="utf-8-sig") as source:
        return [json.loads(line) for line in source if line.strip()]


def stats(values):
    values = sorted(value for value in values if value is not None)
    if not values:
        return {"samples": 0, "p50": None, "p95": None}
    return {"samples": len(values), "p50": statistics.median(values),
            "p95": values[math.ceil(0.95 * len(values)) - 1]}


def unique(rows, key, label):
    indexed = {}
    for row in rows:
        value = key(row)
        if value is None or value in indexed:
            raise ValueError(f"{label}: missing or duplicate key {value!r}")
        indexed[value] = row
    return indexed


def join(client_rows, journal, scores):
    starts = [row for row in journal if row["event"] == "server_start"]
    if len(starts) != 1 or not starts[0].get("server_instance_id"):
        raise ValueError("the journal needs exactly one identifiable server start")
    instance = starts[0]["server_instance_id"]
    events = {"request_done", "request_error", "request_rejected"}
    terminals = [row for row in journal if row["event"] in events]
    if any(row["server_instance_id"] != instance for row in terminals):
        raise ValueError("request journal mixes separate server instances")
    server = unique(terminals, lambda r: r["request"]["sampling"].get("seed"), "server journal")
    client = unique(client_rows, lambda r: r.get("seed"), "client journal")
    if set(server) - set(client):
        raise ValueError("server journal has requests outside the scored client")
    if not client or not scores:
        raise ValueError("no client requests or task scores")

    requests = []
    for seed, row in client.items():
        event = server.get(seed)
        item = row | {"server_instance_id": instance,
                      "server_event": event["event"] if event else None}
        if row["status"] == "ok":
            if not event or event["event"] != "request_done":
                raise ValueError(f"request {seed} completed on the client without server evidence")
            result = event["result"]
            if any(row["usage"][field] != result[field]
                   for field in ("prompt_tokens", "completion_tokens")):
                raise ValueError(f"request {seed} disagrees with server token counts")
            if row["first_ns"] is not None:
                item["client_ttft_s"] = (row["first_ns"] - row["sent_ns"]) / 1e9
            item.update({field: result[field] for field in (
                "completion_tokens", "model_thinking_tokens", "computed_prefill_tokens",
                "prefix_cache_hit_tokens", "prefix_reuse_path")})
            engine = event.get("engine_timing") or {}
            spec = event.get("speculative") or {}
            item.update({"wall_s": (row["done_ns"] - row["sent_ns"]) / 1e9,
                         "queue_wait_s": engine.get("queue_wait_seconds"),
                         "engine_decode_rounds": (engine.get("decode") or {}).get("rounds"),
                         "drafted_tokens": spec.get("drafted_tokens"),
                         "accepted_tokens": spec.get("accepted_tokens"),
                         "restored_host_bytes": (event.get("materialization") or {}).get("restored_host_bytes"),
                         "server_timings_s": event["timings_seconds"]})
        requests.append(item)

    valid = [item for item in requests if item["status"] == "ok"]
    sums = {}
    for field in ("completion_tokens", "model_thinking_tokens", "computed_prefill_tokens",
                  "prefix_cache_hit_tokens", "drafted_tokens", "accepted_tokens",
                  "restored_host_bytes", "engine_decode_rounds"):
        values = [item[field] for item in valid if item[field] is not None]
        sums[field] = sum(values) if values else None
    return {"server_instance_id": instance, "correct_tasks": sum(s["correct"] for s in scores),
            "tasks": len(scores), "requests": len(requests), "completed_requests": len(valid),
            "task_wall_s": stats(s.get("wall_s") for s in scores),
            "request_wall_s": stats(r["wall_s"] for r in valid),
            "client_ttft_s": stats(r.get("client_ttft_s") for r in valid),
            "max_output_gap_s": stats(r["max_output_gap_ns"] / 1e9
                                      for r in valid if r.get("max_output_gap_ns") is not None),
            "queue_wait_s": stats(r["queue_wait_s"] for r in valid),
            "sums": sums, "task_scores": scores, "request_rows": requests}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores-dir", type=Path, required=True)
    parser.add_argument("--server-journal", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = join(read_jsonl(args.scores_dir / "client.jsonl"), read_jsonl(args.server_journal),
                  read_jsonl(args.scores_dir / "scores.jsonl"))
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
    return 0 if (report["completed_requests"] == report["requests"] and
                 report["correct_tasks"] == report["tasks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
