"""Native shared-prefill correctness matrix, not a throughput benchmark.

Compare default arithmetic and all diagnostic per-segment splits. The latter
are a reference for localization, not a proposed production dispatch.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time

from adaptive_replay import require_window
from graph_budget_replay import available_host_mib

WIDTHS = ((22, 42), (23, 42), (22, 43), (9, 64), (9, 65),
          (9, 24, 25, 27), (24, 25, 27, 43), (64, 64, 64, 64))
TOLERANCE = 0.26
FLAGS = ("NINFER_EXPERIMENTAL_SHARED_PREFILL_ARITHMETIC",
         "NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_GDN_PROJECTION",
         "NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_GDN_OUTPUT",
         "NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_FFN",
         "NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_ATTENTION_PROJECTION",
         "NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_ATTENTION_OUTPUT")
HEADER = re.compile(r"shared-prefill widths ([0-9 ]+) sum (\d+)")
READ = re.compile(r"shared-prefill-widths: read (\d+) token (\d+) reused (\d+), "
                  r"computed (\d+), largest log probability change (\S+)")


def analyze(log, status, expected_widths=WIDTHS):
    cases = []
    for line in log.splitlines():
        m = HEADER.fullmatch(line)
        if m:
            widths = tuple(map(int, m[1].split()))
            if widths not in WIDTHS or sum(widths) != int(m[2]):
                raise ValueError("unexpected suffix width")
            cases.append({"widths": widths, "lanes": []})
            continue
        m = READ.fullmatch(line)
        if m:
            if not cases:
                raise ValueError("readout before width header")
            idx, token, reused, computed = map(int, m.groups()[:4])
            delta = float(m[5])
            if not math.isfinite(delta) or delta < 0:
                raise ValueError("nonfinite or negative logprob delta")
            cases[-1]["lanes"].append({"lane": idx, "token": token, "reused": reused,
                "computed": computed, "delta": delta})
    if tuple(c["widths"] for c in cases) != tuple(expected_widths):
        raise ValueError("missing, duplicate or reordered width case")
    for case in cases:
        widths, lanes = case["widths"], case["lanes"]
        if [r["lane"] for r in lanes] != list(range(len(widths))):
            raise ValueError("incomplete or duplicate readout lanes")
        case["max_delta"] = max(r["delta"] for r in lanes)
        case["readout_pass"] = (case["max_delta"] <= TOLERANCE and
            all(r["computed"] == w and r["reused"] > 0
                for r, w in zip(lanes, widths)))
        # Guard-domain classification, not actual route instrumentation.
        case["eligible_shape"] = 64 < sum(widths) <= 256 and all(9 <= w <= 64 for w in widths)
    return {"native_status": status, "native_pass": status == 0 and
            "hybrid prefix real tests passed" in log,
            "readout_pass_cases": sum(c["readout_pass"] for c in cases),
            "cases": cases}


def matrix():
    for index, (kv, eager) in enumerate((("rk8v4", 1), ("rk4v4", 0),
                                         ("rk8v4", 0), ("rk4v4", 1))):
        for split in ((0, 1) if index % 2 == 0 else (1, 0)):
            yield kv, eager, split


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artifact", type=Path, required=True)
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--width65-reference", action="store_true",
                   help="test only the diagnostic 9+65 boundary reference")
    args = p.parse_args()
    if sys.platform != "win32":
        p.error("native Windows required")
    root = Path(__file__).resolve().parents[2]
    build = args.build.resolve(strict=True)
    artifact = args.artifact.resolve(strict=True)
    test = (build / "tests/ninfer_tests.exe").resolve(strict=True)
    require_window(18189)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(("NINFER_SHARED_PREFILL_", "NINFER_HYBRID_", "NINFER_EXPERIMENTAL_")):
            env.pop(key)
    env.update({"NINFER_TEST_ARTIFACT": str(artifact),
                "NINFER_HYBRID_REAL_SCENARIO": "shared-prefill-widths",
                "NINFER_HYBRID_GDN_FP16": "1", "NINFER_KV_COPY_TRACE": "0"})
    env["PATH"] = os.pathsep.join(map(str, (build / "tests",
        build / "portable/backends/cuda13"))) + os.pathsep + env["PATH"]
    arms = [arm for arm in matrix() if not args.width65_reference or arm[2]]
    widths = ((9, 65),) if args.width65_reference else WIDTHS
    if args.width65_reference:
        env.update({"NINFER_HYBRID_SHARED_PREFILL_CASE": "9,65",
                    "NINFER_SHARED_PREFILL_DIAGNOSTIC_WIDTH65": "1"})
    with test.open("rb") as f:
        exe_sha = hashlib.file_digest(f, "sha256").hexdigest()
    (out / "config.json").write_text(json.dumps({
        "source": sp.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
        "test_sha256": exe_sha, "artifact": str(artifact),
        "artifact_size": artifact.stat().st_size, "artifact_mtime_ns": artifact.stat().st_mtime_ns,
        "widths": widths, "matrix": arms, "tolerance": TOLERANCE,
        "width65_reference": args.width65_reference,
    }, indent=2))
    results = []
    for kv, eager, split in arms:
        label = f"{kv}-eager{eager}-split{split}"
        row = {"label": label, "kv": kv, "eager": bool(eager), "split": bool(split)}
        results.append(row)
        try:
            require_window(18189)
            row["host_before_mib"] = available_host_mib()
            if row["host_before_mib"] < 6144:
                raise RuntimeError("available host RAM below small-fixture 6 GiB guard")
            print(label, flush=True)
            case_env = env | {k: str(split) for k in FLAGS} | {
                "NINFER_HYBRID_KV_DTYPE": kv, "NINFER_HYBRID_SHARED_PREFILL_EAGER": str(eager)}
            started = time.monotonic()
            log = out / f"{label}.log"
            with log.open("xb") as f:
                status = sp.run([str(test), "ninfer_qwen3_5_hybrid_prefix_real_test"],
                                cwd=root, env=case_env, stdout=f, stderr=sp.STDOUT,
                                timeout=360).returncode
            row["wall_s"] = time.monotonic() - started
            row["host_after_mib"] = available_host_mib()
            row.update(analyze(log.read_text(encoding="utf-8", errors="replace"), status, widths))
            print(label, row["native_status"], row["readout_pass_cases"], "/", len(widths), flush=True)
        except (RuntimeError, ValueError, OSError, sp.TimeoutExpired) as exc:
            row["error"] = str(exc)
            print(label, row["error"], flush=True)
            if isinstance(exc, (RuntimeError, sp.TimeoutExpired)):
                break
        finally:
            (out / "results.json").write_text(json.dumps(results, indent=2))
    summary = {"completed_arms": sum("cases" in r for r in results), "expected_arms": len(arms),
               "native_pass_arms": sum(bool(r.get("native_pass")) for r in results),
               "readout_pass_cases": sum(r.get("readout_pass_cases", 0) for r in results),
               "expected_cases": len(arms) * len(widths),
               "width65_reference": args.width65_reference,
               "split_eligible_zero_cases": sum(c["eligible_shape"] and c["max_delta"] == 0
                   for r in results if r["split"] for c in r.get("cases", []))}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary, flush=True)
    return 0 if summary["native_pass_arms"] == len(arms) else 1


if __name__ == "__main__":
    raise SystemExit(main())
