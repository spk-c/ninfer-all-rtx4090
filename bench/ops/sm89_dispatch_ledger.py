#!/usr/bin/env python3
"""Summarize the opt-in SM89 dispatch ledger (src/ops/common/dispatch_ledger.h).

The ledger is written by a process that ran with NINFER_DISPATCH_LEDGER=1 and
NINFER_DISPATCH_LEDGER_OUT=<path>. Each row is one executed decision
(route, tag, a, b, c, d, count). This script decodes the per-route tag conventions and prints
a table, so a run can answer which route executed and with which geometry.

Usage:
  python bench/ops/sm89_dispatch_ledger.py ledger.csv [--json out.json] [--emit-texas]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict

GGML_TYPES = {
    0: "f32", 1: "f16", 2: "q4_0", 3: "q4_1", 6: "q5_0", 7: "q5_1", 8: "q8_0", 9: "q8_1",
    10: "q2_k", 11: "q3_k", 12: "q4_k", 13: "q5_k", 14: "q6_k", 15: "q8_k",
    16: "iq2_xxs", 17: "iq2_xs", 18: "iq3_xxs", 19: "iq1_s", 20: "iq4_nl", 21: "iq3_s",
    22: "iq2_s", 23: "iq4_xs", 24: "i8", 25: "i16", 26: "i32", 27: "i64", 28: "f64",
    29: "iq1_m", 30: "bf16", 34: "tq1_0", 35: "tq2_0", 39: "mxfp4", 40: "nvfp4",
}

UNLOCK_OUTCOMES = {
    0: "hit", 1: "switch_off", 2: "geometry", 3: "alignment", 4: "in_capture",
    5: "no_plan", 6: "plan_invalid", 7: "submit_failed",
}

DTYPES = {0: "f32", 1: "f16", 2: "bf16"}


def fmt_type(value: int) -> str:
    return GGML_TYPES.get(value, str(value))


def describe(route: str, tag: int, a: int, b: int, c: int, d: int) -> dict:
    """Decode one ledger row into named fields; unknown routes keep the raw quad."""
    out: dict = {"route": route}
    if route == "unlock_lt":
        outcome = tag >> 8
        dtype = tag & 0xFF
        out.update(outcome=UNLOCK_OUTCOMES.get(outcome, str(outcome)), out_dtype=DTYPES.get(dtype, str(dtype)),
                   m=a, n=b, k=c, ld=d)
    elif route == "mmq_matrix":
        out.update(format=fmt_type(tag & 0x7FFF), tuned=bool(tag & 0x8000), rows=a, columns=b, k=c, tile=d)
    elif route == "mmq_moe":
        out.update(format=fmt_type(tag & 0x3FFF), tail=bool(tag & 0x4000), tuned=bool(tag & 0x8000),
                   rows=a, k=b, columns=c, tile=d)
    elif route == "moe_fixed":
        out.update(variant=tag or "scalar", tokens=a, hidden=b, pairs=c, per_token=d)
    elif route == "sparse_attention":
        kernel = {0x0000: "simt", 0x8000: "tuned_simt", 0x4000: "tensor_core",
                  0x2000: "split_simt"}.get(tag & 0xF000, hex(tag & 0xF000))
        # Archived ledgers with the high-nibble kernel layout used bit 0 for partials.
        out.update(kernel=kernel, page_shift=(tag >> 8) & 0x0F, split=bool(tag & 0x11), tokens=a,
                   group=b, page_tokens=c, heads=d)
    elif route == "hyper_connection":
        variant = {1: "plain", 2: "grouped_inject", 3: "fused_norm_inject"}.get(tag, str(tag))
        out.update(variant=variant, tokens=a, hidden=b, streams=c, rows=d)
    elif route == "kv_stage":
        out.update(first_position=a, pages=b, kib_per_plane=c, plane=d)
    elif route == "kv_read":
        out.update(path={1: "pooled", 2: "staged"}.get(tag, str(tag)), tokens=a,
                   first_position=b, page_tokens=c, kv_heads=d)
    else:
        out.update(tag=tag, a=a, b=b, c=c, d=d)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", help="CSV written by NINFER_DISPATCH_LEDGER_OUT")
    parser.add_argument("--json", dest="json_path", help="write the decoded rows as JSON")
    parser.add_argument("--top", type=int, default=40, help="rows printed per route (default 40)")
    args = parser.parse_args(argv)

    rows: list[dict] = []
    overflow = 0
    with open(args.ledger, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for record in reader:
            if record["route"] == "slot_overflow":
                overflow = int(record["count"])
                continue
            rows.append(describe(record["route"], int(record["tag"]), int(record["a"]),
                                 int(record["b"]), int(record["c"]), int(record["d"])) |
                        {"count": int(record["count"])})

    by_route: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_route[row["route"]].append(row)

    for route in sorted(by_route):
        entries = sorted(by_route[route], key=lambda r: (-r["count"], r["route"]))
        total = sum(r["count"] for r in entries)
        note = ""
        if route == "kv_stage":
            kib = sum(r["count"] * r.get("kib_per_plane", 0) for r in entries)
            note = f", {kib / 1024:,.1f} MiB restaged"
        print(f"== {route}: {len(entries)} distinct decisions, {total} recorded calls{note}")
        for entry in entries[: args.top]:
            fields = {k: v for k, v in entry.items() if k not in ("route", "count")}
            print(f"   {entry['count']:>10}  " + " ".join(f"{k}={v}" for k, v in fields.items()))
        if len(entries) > args.top:
            print(f"   ... {len(entries) - args.top} more")
    if overflow:
        print(f"!! {overflow} recordings dropped: the 8192-slot ledger is full")

    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as handle:
            json.dump({"rows": rows, "dropped": overflow}, handle, indent=2)
        print(f"wrote {args.json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
