"""Matched scored prefill-chunk screen on native Windows/SM89.

Pin physical KV capacity and all other serving parameters. Keep both
task quality and work-count equivalence separate from elapsed-time results.
The larger workspace of a wider chunk can trade away automatic KV capacity;
this explicit-capacity screen is deliberately not a production approval.
"""
import argparse
import csv
import json
from pathlib import Path
import statistics
import sys

from adaptive_replay import arg_value, compare_pair, require_window, run_arm
from fused_copy_replay import digest, FATAL

CHUNKS = (4096, 2048, 8192)
MIN_FREE = 768


def with_chunk(cfg, chunk):
    if chunk not in CHUNKS:
        raise ValueError("unsupported experiment chunk")
    args = list(cfg["Arguments"])
    arg_value(args, "--prefill-chunk")
    args[args.index("--prefill-chunk") + 1] = str(chunk)
    return cfg | {"Arguments": args}


def compare(control, candidate, chunk):
    if (control["engine_comparison"]["prefill_chunk"] != 4096 or
            candidate["engine_comparison"]["prefill_chunk"] != chunk):
        return {"configuration_mismatch": True}
    def normalize(arm):
        return arm | {"engine_comparison": {
            k: v for k, v in arm["engine_comparison"].items() if k != "prefill_chunk"}}
    result = compare_pair(normalize(control), normalize(candidate))
    if "wall_change_pct" not in result:
        return result
    if control["fatal_diagnostics"] or candidate["fatal_diagnostics"]:
        return {"qualification_failed": True, "reason": "fatal server diagnostics"}
    matched = control["sums"] == candidate["sums"] and control["requests"] == candidate["requests"]
    free = candidate["min_board_free_mib"]
    return result | {
        "matched_work": matched,
        "long_wall_change_pct": 100 * (candidate["by_task"]["long"] / control["by_task"]["long"] - 1),
        "reserve_pass": free is not None and free >= MIN_FREE,
        "startup_free_delta_mib": candidate["startup_free_mib"] - control["startup_free_mib"],
        "workspace_delta_mib": candidate["workspace_mib"] - control["workspace_mib"],
    }


def board_free(path):
    values = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream, skipinitialspace=True):
            try:
                values.append(float(row["memory.free [MiB]"].split()[0]))
            except (KeyError, ValueError, IndexError, AttributeError):
                continue
    return min(values) if values else None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--launcher", type=Path, required=True)
    p.add_argument("--executable", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--host-mib", type=int, default=8192, choices=(8192, 12288))
    p.add_argument("--kv-capacity", type=int, default=196608)
    p.add_argument("--port", type=int, default=18189)
    p.add_argument("--rounds", type=int, default=3, choices=(1, 3))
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
    dll = exe.parent / "backends/cuda13"
    (out / "config.json").write_text(json.dumps({
        "chunks": CHUNKS, "rounds": args.rounds, "host_mib": args.host_mib,
        "physical_kv": args.kv_capacity, "min_free_mib": MIN_FREE,
        "sha256": {x.name: digest(x) for x in
                   (exe, dll / "ninfer-runtime.dll", dll / "ninfer_kernels.dll")},
        "launcher_sha256": digest(args.launcher), "reference_sha256": digest(reference),
    }, indent=2))
    rows = []
    rejected = set()
    for rep in range(args.rounds):
        order = CHUNKS[rep:] + CHUNKS[:rep]
        row = {"rep": rep, "order": order, "arms": {}, "errors": {}, "comparisons": {}}
        rows.append(row)
        try:
            for chunk in order:
                if chunk in rejected:
                    row["errors"][str(chunk)] = "not retried after failed safety/qualification gate"
                    continue
                print(rep, "prefill", chunk, flush=True)
                directory = out / f"{rep}-{chunk}"
                try:
                    arm = run_arm(root, with_chunk(cfg, chunk), directory, reference, False,
                                  args.host_mib, args.kv_capacity, args.port, 42+rep*10000,
                                  server_env={"NINFER_EXPERIMENTAL_KV_COPY_SM89": "0",
                                              "NINFER_KV_COPY_TRACE": "0",
                                              "NINFER_EXPERIMENTAL_SHARED_PREFILL_ARITHMETIC": "0"},
                                  startup_min_free_mib=MIN_FREE)
                    with (directory / "journal.jsonl").open(encoding="utf-8") as f:
                        start = json.loads(next(f))
                    mem = start["memory"]
                    arm["startup_free_mib"] = mem["available_after_startup_bytes"] / 2**20
                    arm["workspace_mib"] = mem["workspace"]["capacity_bytes"] / 2**20
                    arm["min_board_free_mib"] = board_free(directory / "gpu.csv")
                    log = (directory / "server.log").read_text(encoding="utf-8", errors="replace")
                    arm["fatal_diagnostics"] = [s for s in FATAL if s in log.lower()]
                    row["arms"][str(chunk)] = arm
                    check = compare(arm | {"engine_comparison":
                                        arm["engine_comparison"] | {"prefill_chunk":4096}}, arm, chunk)
                    if ("wall_change_pct" not in check or not check["reserve_pass"]):
                        raise RuntimeError("arm failed task, configuration or VRAM safety screen")
                    print(json.dumps({"chunk": chunk, "wall_s": arm["wall_s"],
                                      "min_free_mib": arm["min_board_free_mib"],
                                      "startup_free_mib": arm["startup_free_mib"],
                                      "workspace_mib": arm["workspace_mib"]}), flush=True)
                except (RuntimeError, ValueError, OSError, KeyError) as error:
                    row["errors"][str(chunk)] = str(error)
                    rejected.add(chunk)
                    print("rejected", chunk, str(error), flush=True)
                    if chunk == 4096:
                        raise
            if "4096" in row["arms"]:
                for chunk in CHUNKS:
                    if str(chunk) in row["arms"] and str(chunk) not in row["errors"]:
                        row["comparisons"][str(chunk)] = compare(
                            row["arms"]["4096"], row["arms"][str(chunk)], chunk)
        finally:
            (out / "rounds.json").write_text(json.dumps(rows, indent=2))
    summary = {}
    for chunk in CHUNKS:
        items = [r["comparisons"][str(chunk)] for r in rows if str(chunk) in r["comparisons"]]
        valid = [v for v in items if "wall_change_pct" in v and v["reserve_pass"]]
        matched = [v for v in valid if v["matched_work"]]
        summary[str(chunk)] = {"valid_rounds": len(valid), "matched_rounds": len(matched),
            "expected_rounds": args.rounds,
            "median_wall_change_pct": statistics.median(v["wall_change_pct"] for v in valid) if valid else None,
            "median_matched_wall_change_pct": statistics.median(v["wall_change_pct"] for v in matched) if matched else None,
            "median_long_wall_change_pct": statistics.median(v["long_wall_change_pct"] for v in valid) if valid else None,
            "screen_pass": len(matched) == args.rounds and all(v["wall_change_pct"] <= 2 for v in matched)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary, flush=True)
    return 0 if summary["4096"]["screen_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
