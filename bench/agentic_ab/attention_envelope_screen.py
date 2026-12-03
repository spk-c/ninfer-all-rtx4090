"""Screen exact versus broad causal-attention envelopes on Huihui's SM89 geometry.

Same physical page capacity, inputs, codec, width and cache conditioning.
This is a synthetic public-Op screen, not proof of model quality or speed.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess as sp
import sys

from adaptive_replay import require_window
from graph_budget_replay import available_host_mib

CAPACITY = 196608
WIDTHS = (1, 4, 8)
CONTEXTS = (4096, 8192, 32768, 131072, 195584)
CODECS = ("rk8v4", "rk4v4")


def read_arm(path, codec, broad):
    rows = {}
    with path.open(newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            key = (int(r["W"]), int(r["row_contexts"]), r["cache"])
            width, context, _ = key
            visible = width + context
            if (r["entry"], r["geometry"], r["kv_dtype"], r["mapping"],
                r["execution"], r["gate"], int(r["B"]), int(r["graph_calls"])) != (
                    "append", "d256-h24-kv4", codec, "fragmented",
                    "graph", "off", 1, 1):
                raise ValueError("unexpected benchmark configuration")
            if (int(r["table_capacity"]) != CAPACITY or
                int(r["envelope_min"]) != (1 if broad else visible) or
                int(r["envelope_max"]) != (CAPACITY if broad else visible) or
                r["valid_columns"] != str(width) or r["table_rows"] != "0"):
                raise ValueError("unexpected table/envelope/row configuration")
            if key in rows:
                raise ValueError("duplicate benchmark shape")
            median = float(r["median_us"])
            if not math.isfinite(median) or median <= 0 or int(r["graph_nodes"]) <= 0:
                raise ValueError("invalid graph timing")
            if not r["output_hash"] or int(r["output_hash"], 16) == 0:
                raise ValueError("missing output fingerprint")
            if int(r["workspace_peak_bytes"]) > int(r["workspace_bytes"]):
                raise ValueError("workspace overflow")
            route = int(r["route_family"])
            if route not in (0, 1, 2):
                raise ValueError("invalid route family")
            rows[key] = r
    expected = {(w, c, cache) for w in WIDTHS for c in CONTEXTS for cache in ("cold", "warm")}
    if set(rows) != expected:
        raise ValueError("incomplete shape coverage")
    return rows


def compare(exact, broad):
    if set(exact) != set(broad):
        raise ValueError("unmatched shape coverage")
    result = []
    for key in sorted(exact):
        a, b = exact[key], broad[key]
        result.append({"width": key[0], "context": key[1], "cache": key[2],
                       "exact_us": float(a["median_us"]), "broad_us": float(b["median_us"]),
                       "exact_change_pct": 100 * (float(a["median_us"]) / float(b["median_us"]) - 1),
                       "same_output_hash": a["output_hash"] == b["output_hash"],
                       "same_route_family": a["route_family"] == b["route_family"],
                       "exact_workspace_bytes": int(a["workspace_bytes"]),
                       "broad_workspace_bytes": int(b["workspace_bytes"]),
                       "exact_nodes": int(a["graph_nodes"]), "broad_nodes": int(b["graph_nodes"])})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if sys.platform != "win32":
        p.error("native Windows required")
    exe = args.probe.resolve(strict=True)
    require_window(18189)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join(map(str, (exe.parent, exe.parent.parent / "portable/backends/cuda13"))) + os.pathsep + env["PATH"]
    with exe.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    config = {"binary_sha256": sha, "capacity": CAPACITY, "widths": WIDTHS,
              "contexts": CONTEXTS, "codecs": CODECS, "warmup": 5, "repeat": 21,
              "order": "two AB/BA pairs per codec"}
    (out / "config.json").write_text(json.dumps(config, indent=2))
    results = []
    for rep in range(2):
        for codec in CODECS[::1 if rep == 0 else -1]:
            row = {"rep": rep, "codec": codec}
            results.append(row)
            try:
                arms = {}
                for broad in ((False, True) if rep == 0 else (True, False)):
                    require_window(18189)
                    if available_host_mib() < 6144:
                        raise RuntimeError("available host RAM below 6 GiB")
                    label = f"{rep}-{codec}-{'broad' if broad else 'exact'}"
                    print(label, flush=True)
                    path = out / f"{label}.csv"
                    cmd = [str(exe), "--entry", "append", "--geometry", "d256-h24-kv4",
                           "--kv-dtype", codec, "--batch", "1",
                           "--tokens", ",".join(map(str, WIDTHS)),
                           "--context", ",".join(map(str, CONTEXTS)),
                           "--execution", "graph", "--cache", "both", "--mapping", "fragmented",
                           "--gate", "off", "--wide", "--warmup", "5", "--repeat", "21",
                           "--table-capacity", str(CAPACITY), "--check-output", "--csv-out", str(path)]
                    if broad:
                        cmd.extend(("--envelope-max", str(CAPACITY)))
                    (out / f"{label}.command.json").write_text(json.dumps(cmd, indent=2))
                    with (out / f"{label}.log").open("xb") as f:
                        sp.run(cmd, env=env, stdout=f, stderr=sp.STDOUT, check=True, timeout=300)
                    arms[broad] = read_arm(path, codec, broad)
                row["cases"] = compare(arms[False], arms[True])
                print(codec, "matched hashes", sum(c["same_output_hash"] for c in row["cases"]),
                      "/", len(row["cases"]), flush=True)
            finally:
                (out / "results.json").write_text(json.dumps(results, indent=2))
    summary = {}
    for codec in CODECS:
        cases = [c for r in results if r["codec"] == codec for c in r["cases"]]
        matched = [c for c in cases if c["same_output_hash"] and c["same_route_family"]]
        summary[codec] = {"cases": len(cases), "matched_hash_and_route": len(matched),
                          "median_exact_change_pct": statistics.median(c["exact_change_pct"] for c in cases),
                          "matched_median_exact_change_pct": statistics.median(c["exact_change_pct"] for c in matched) if matched else None}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary, flush=True)


if __name__ == "__main__":
    main()
