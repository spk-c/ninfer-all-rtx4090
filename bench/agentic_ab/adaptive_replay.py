#!/usr/bin/env python3
"""Matched fixed/adaptive DFlash2 scored replay on native Windows.

Derived from the local 2026-12-02 roadmap screening driver. Explicit physical
KV capacity prevents adaptive graph reservations from confounding the comparison.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import socket
import statistics
import subprocess as sp
import sys
import time
from urllib.request import urlopen


TASKS = ("read", "mixed", "long")
ENGINE_KEYS = (
    "max_context", "kv_capacity", "kv_cache", "prefill_chunk", "max_concurrency",
    "speculative_backend", "speculative_draft_window", "ngram_draft_window",
    "ngram_min_match", "gdn_state_fp16", "cuda_graph",
)


def arg_value(args, name):
    if args.count(name) != 1 or args.index(name) == len(args) - 1:
        raise ValueError(f"expected exactly one value for {name}")
    value = args[args.index(name) + 1]
    if value.startswith("--"):
        raise ValueError(f"missing value for {name}")
    return value


def arm_arguments(base, *, adaptive, host_mib, kv_capacity, port, journal):
    args = list(base)
    if "--adaptive-mtp" in args:
        raise ValueError("the launcher must provide a fixed control")
    if arg_value(args, "--host") != "127.0.0.1":
        raise ValueError("qualification server must bind to loopback")
    if arg_value(args, "--spec") != "dflash2":
        raise ValueError("this driver compares DFlash2 only")
    if kv_capacity < int(arg_value(args, "--max-context")):
        raise ValueError("physical KV capacity cannot be below logical context")
    for flag, value in (
        ("--host-cache-mib", host_mib), ("--kv-capacity", kv_capacity),
        ("--port", port), ("--request-log-jsonl", journal),
    ):
        arg_value(args, flag)
        args[args.index(flag) + 1] = str(value)
    # An automatic memory-headroom policy is incompatible with explicit capacity.
    # Remove it from both isolated arms, not from the source launcher.
    if "--kv-headroom-mib" in args:
        arg_value(args, "--kv-headroom-mib")
        start = args.index("--kv-headroom-mib")
        del args[start:start + 2]
    if adaptive:
        args.append("--adaptive-mtp")
    return args


def require_window(port):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))
    active = sp.check_output(["tasklist", "/FO", "CSV", "/NH"], text=True,
                             errors="replace").lower()
    busy = ("ninfer-serve", "ninfer_bench", "ninfer_tests", "ninfer_qwen_logprob_probe",
            "ninfer_causal_attention_probe", "ninja", "nvcc")
    if any(f'"{name}.exe"' in active for name in busy):
        raise RuntimeError("another inference or compilation process owns the verification window")


def engine_identity(start, *, adaptive, host_mib, kv_capacity):
    engine = start["engine"]
    expected_mode = "adaptive" if adaptive else "fixed"
    if engine["mtp_policy"] != expected_mode:
        raise ValueError("server applied the wrong draft policy")
    if engine["kv_capacity"] != kv_capacity:
        raise ValueError("server applied the wrong physical KV capacity")
    if start["memory"]["host_cache_budget_bytes"] != host_mib << 20:
        raise ValueError("server applied the wrong host-cache budget")
    return {key: engine[key] for key in ENGINE_KEYS}


def compare_pair(fixed, adaptive):
    if fixed["engine_comparison"] != adaptive["engine_comparison"]:
        return {"configuration_mismatch": True}
    for arm in (fixed, adaptive):
        if (arm["replay_status"] != 0 or arm["metrics_status"] != 0 or
                arm["correct_tasks"] != len(TASKS) or arm["tasks"] != len(TASKS) or
                arm["requests"] <= 0 or arm["completed_requests"] != arm["requests"] or
                set(arm["by_task"]) != set(TASKS) or arm["wall_s"] <= 0):
            return {"qualification_failed": True}
    return {"wall_change_pct": 100 * (adaptive["wall_s"] / fixed["wall_s"] - 1)}


def summarize_gpu(path):
    """Board-wide samples, including startup; never attribute them to the process alone."""
    columns = {
        "power_w": "power.draw [W]", "vram_mib": "memory.used [MiB]",
        "temperature_c": "temperature.gpu", "utilization_pct": "utilization.gpu [%]",
    }
    values = {key: [] for key in columns}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream, skipinitialspace=True):
            for key, column in columns.items():
                try:
                    value = float(row[column].strip().split()[0])
                except (KeyError, ValueError, IndexError, AttributeError):
                    continue
                values[key].append(value)
    return {key: {"samples": len(samples),
                  "median": statistics.median(samples) if samples else None,
                  "peak": max(samples) if samples else None}
            for key, samples in values.items()}


def run_arm(root, cfg, directory, reference, adaptive, host_mib, kv_capacity, port, seed, *,
            server_env=None, startup_min_free_mib=None, duration_s=None):
    directory.mkdir()
    exe = Path(cfg["Executable"]).resolve(strict=True)
    journal = directory / "journal.jsonl"
    args = arm_arguments(cfg["Arguments"], adaptive=adaptive, host_mib=host_mib,
                         kv_capacity=kv_capacity, port=port, journal=journal)
    require_window(port)
    # Local-only evidence; never publish launcher arguments containing secrets.
    (directory / "launch.json").write_text(json.dumps([str(exe), *args], indent=2), encoding="utf-8")
    fields = ("timestamp,temperature.gpu,clocks.current.sm,clocks.current.memory,"
              "power.limit,power.draw,memory.used,memory.free,utilization.gpu")
    with (directory / "server.log").open("xb") as server_log, (directory / "gpu.csv").open("xb") as gpu_log:
        monitor = sp.Popen(["nvidia-smi", "--query-gpu=" + fields, "--format=csv", "-lms", "250"],
                           stdout=gpu_log, stderr=sp.STDOUT, creationflags=sp.CREATE_NO_WINDOW)
        proc = None
        try:
            proc = sp.Popen([str(exe), *args], cwd=exe.parent, stdout=server_log,
                            stderr=sp.STDOUT, creationflags=sp.CREATE_NO_WINDOW,
                            env=None if server_env is None else os.environ | server_env)
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline and proc.poll() is None:
                try:
                    with urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as resp:
                        if json.load(resp).get("status") == "ok":
                            break
                except (OSError, ValueError):
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError(f"server readiness failed, see {directory / 'server.log'}")
            # Refuse a confounded or silently reduced allocation before running the tasks.
            with journal.open(encoding="utf-8") as source:
                start = json.loads(next(source))
            identity = engine_identity(start, adaptive=adaptive, host_mib=host_mib,
                                       kv_capacity=kv_capacity)
            if startup_min_free_mib is not None and (
                    start["memory"]["available_after_startup_bytes"] < startup_min_free_mib * 2**20):
                raise RuntimeError("startup VRAM below selected screening floor")
            suite = root / "bench/agentic_ab"
            scores = directory / "scores"
            cmd = [sys.executable, "-u", str(suite / "scored_replay.py"),
                   "--port", str(port), "--out", str(scores), "--reference", str(reference),
                   "--seed", str(seed)]
            if "--model-id" in args:
                cmd.extend(("--model-id", arg_value(args, "--model-id")))
            for task in TASKS:
                cmd.extend(("--task", task))
            if duration_s is not None:
                cmd.extend(("--duration-seconds", str(duration_s)))
            with (directory / "replay.log").open("xb") as log:
                result = sp.run(cmd, stdout=log, stderr=sp.STDOUT,
                                timeout=360 if duration_s is None else duration_s + 240,
                                check=False)
        finally:
            for process in (proc, monitor):
                if process is not None and process.poll() is None:
                    process.terminate()
                    process.wait(timeout=20)
    metrics = directory / "metrics.json"
    proc_metrics = sp.run([sys.executable, str(suite / "scored_metrics.py"), "--scores-dir", str(scores),
                           "--server-journal", str(journal), "--out", str(metrics)], check=False)
    if not metrics.is_file():
        raise RuntimeError(f"metrics absent after replay: {directory}")
    run = json.loads(metrics.read_text(encoding="utf-8"))
    row = {name: run[name] for name in ("correct_tasks", "tasks", "requests", "completed_requests",
                                      "client_ttft_s", "max_output_gap_s", "queue_wait_s",
                                      "sums", "server_instance_id")}
    return row | {"wall_s": sum(task.get("wall_s", 0) for task in run["task_scores"]),
                  "by_task": {task["task"]: task.get("wall_s") for task in run["task_scores"]},
                  "replay_status": result.returncode, "metrics_status": proc_metrics.returncode,
                  "engine_comparison": identity,
                  "gpu_board_samples_including_startup": summarize_gpu(directory / "gpu.csv"),
                  "applied_draft_policy": "adaptive" if adaptive else "fixed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True,
                        help="CheckOnly launcher JSON with Executable and Arguments")
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--host-cache-mib", type=int, default=24576, choices=(8192, 12288, 24576))
    parser.add_argument("--kv-capacity", type=int, required=True,
                        help="identical explicit physical KV capacity for both arms")
    parser.add_argument("--port", type=int, required=True, help="isolated loopback port")
    parser.add_argument("--pairs", type=int, default=5, choices=range(1, 6))
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("this native qualification driver requires Windows")
    if not 1024 <= args.port <= 65535:
        parser.error("port must be in 1024..65535")
    launcher = args.launcher.resolve(strict=True)
    cfg = json.loads(launcher.read_text(encoding="utf-8-sig"))
    ref = args.reference.resolve(strict=True)
    root = Path(__file__).resolve().parents[2]
    out = args.out.resolve()
    arm_arguments(cfg["Arguments"], adaptive=False, host_mib=args.host_cache_mib,
                  kv_capacity=args.kv_capacity, port=args.port, journal=out / "unused.jsonl")
    require_window(args.port)
    out.mkdir(parents=True, exist_ok=False)
    (out / "config.json").write_text(json.dumps({
        "launcher_sha256": hashlib.sha256(launcher.read_bytes()).hexdigest(),
        "reference_sha256": hashlib.sha256(ref.read_bytes()).hexdigest(),
        "host_cache_mib": args.host_cache_mib, "kv_capacity": args.kv_capacity,
        "pairs": args.pairs, "port": args.port, "tasks": TASKS,
    }, indent=2), encoding="utf-8")
    pairs = []
    for rep in range(args.pairs):
        order = ["fixed", "adaptive"] if rep % 2 == 0 else ["adaptive", "fixed"]
        seed = 42 + rep * 10000
        pair = {"rep": rep, "order": order, "seed": seed, "host_cache_mib": args.host_cache_mib,
                "kv_capacity": args.kv_capacity}
        pairs.append(pair)
        try:
            for arm in order:
                print(f"{rep}: {arm}", flush=True)
                pair[arm] = run_arm(root, cfg, out / f"{rep}-{arm}", ref, arm == "adaptive",
                                    args.host_cache_mib, args.kv_capacity, args.port, seed)
                print(json.dumps(pair[arm]), flush=True)
            pair.update(compare_pair(pair["fixed"], pair["adaptive"]))
        finally:
            (out / "pairs.json").write_text(json.dumps(pairs, indent=2), encoding="utf-8")
    valid = [row["wall_change_pct"] for row in pairs if "wall_change_pct" in row]
    print(json.dumps({"valid_pairs": len(valid), "expected_pairs": args.pairs,
                      "median_task_wall_change_pct": statistics.median(valid) if valid else None}))
    return 0 if len(valid) == args.pairs else 1


if __name__ == "__main__":
    raise SystemExit(main())
