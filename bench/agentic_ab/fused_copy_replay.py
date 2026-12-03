"""Matched experimental KV tail-copy replay using the same rebuilt server.

Trace runs establish actual routing; separate uninstrumented pairs measure
wall time. All scored requests must join the native journal. No default
promotion or production installation changes are performed by this driver.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys

from adaptive_replay import compare_pair, require_window, run_arm

ROUTE = re.compile(r"\[kv-copy\] (direct|fused) planes=(\d+) order=(page|head)")
FATAL = ("fatal ", "cuda_error", "out of memory", "cuda error", "invariant failure")


def routes(log):
    return dict(collections.Counter(
        "/".join(match.groups()) for match in ROUTE.finditer(log)))


def qualify(control, candidate, trace=False):
    result = compare_pair(control, candidate)
    if "wall_change_pct" not in result:
        return result
    if control["fatal_diagnostics"] or candidate["fatal_diagnostics"]:
        return {"qualification_failed": True, "reason": "fatal server diagnostics"}
    if control["sums"] != candidate["sums"] or control["requests"] != candidate["requests"]:
        return {"qualification_failed": True, "reason": "different workload counters"}
    if trace:
        a, b = control["routes"], candidate["routes"]
        if any(k.startswith("fused/") for k in a):
            return {"qualification_failed": True, "reason": "fused route in control"}
        direct = sum(a.values())
        fused = sum(v for k, v in b.items() if k.startswith("fused/"))
        if direct != sum(b.values()):
            return {"qualification_failed": True, "reason": "different copy count"}
        result["route_calls"] = direct
        result["fused_calls"] = fused
        result["route_coverage"] = fused > 0
    return result


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--launcher", type=Path, required=True)
    p.add_argument("--executable", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--host-mib", type=int, default=8192, choices=(8192, 12288))
    p.add_argument("--kv-capacity", type=int, default=196608)
    p.add_argument("--port", type=int, default=18189)
    p.add_argument("--pairs", type=int, default=3, choices=(1, 2, 3, 5))
    args = p.parse_args()
    if sys.platform != "win32" or not 1024 <= args.port <= 65535:
        p.error("native Windows and unprivileged loopback port required")
    root = Path(__file__).resolve().parents[2]
    exe = args.executable.resolve(strict=True)
    if exe.parent != (root / "build/roadmap-sm89/portable").resolve():
        p.error("use the isolated rebuilt portable executable")
    cfg = json.loads(args.launcher.read_text(encoding="utf-8-sig"))
    cfg["Executable"] = str(exe)
    reference = args.reference.resolve(strict=True)
    require_window(args.port)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    runtime = exe.parent / "backends/cuda13/ninfer-runtime.dll"
    kernels = exe.parent / "backends/cuda13/ninfer_kernels.dll"
    (out / "config.json").write_text(json.dumps({
        "executable": str(exe), "sha256": {str(x.name): digest(x) for x in (exe, runtime, kernels)},
        "launcher_sha256": digest(args.launcher), "reference_sha256": digest(reference),
        "host_mib": args.host_mib, "physical_kv": args.kv_capacity, "pairs": args.pairs,
    }, indent=2))
    rows = []
    for rep in range(-1, args.pairs):
        trace = rep == -1
        name = "trace" if trace else str(rep)
        row = {"rep": rep, "trace": trace, "arms": {}}
        rows.append(row)
        try:
            for enabled in ((0, 1) if rep % 2 == 0 else (1, 0)):
                print(name, "fused", enabled, flush=True)
                directory = out / f"{name}-{enabled}"
                arm = run_arm(root, cfg, directory, reference, False, args.host_mib,
                              args.kv_capacity, args.port, 42 + (rep+1)*10000,
                              server_env={"NINFER_EXPERIMENTAL_KV_COPY_SM89": str(enabled),
                                          "NINFER_KV_COPY_TRACE": str(int(trace)),
                                          "NINFER_EXPERIMENTAL_SHARED_PREFILL_ARITHMETIC": "0"})
                log = (directory / "server.log").read_text(encoding="utf-8", errors="replace")
                arm["routes"] = routes(log)
                arm["fatal_diagnostics"] = [s for s in FATAL if s in log.lower()]
                row["arms"][str(enabled)] = arm
                print(json.dumps({"wall_s": arm["wall_s"], "routes": arm["routes"],
                                  "correct_tasks": arm["correct_tasks"]}), flush=True)
            row.update(qualify(row["arms"]["0"], row["arms"]["1"], trace))
        finally:
            (out / "pairs.json").write_text(json.dumps(rows, indent=2))
    valid = [r["wall_change_pct"] for r in rows if not r["trace"] and "wall_change_pct" in r]
    coverage = rows[0].get("route_coverage", False)
    summary = {"valid_pairs": len(valid), "expected_pairs": args.pairs,
               "route_coverage": coverage, "trace_fused_calls": rows[0].get("fused_calls"),
               "median_paired_wall_change_pct": statistics.median(valid) if valid else None,
               "screen_pass": len(valid) == args.pairs and coverage and max(valid) <= 2}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary, flush=True)
    return 0 if summary["screen_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
