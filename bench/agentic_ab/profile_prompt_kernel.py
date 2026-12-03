"""Profile the existing SM89 RK8V4 prompt kernel at short and long histories.

Counter diagnostics only; replayed NCU duration is not a throughput comparison.
Do not modify GPU clocks or production settings.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess as sp
import sys

from adaptive_replay import require_window
from graph_budget_replay import available_host_mib
from fused_copy_replay import digest

SECTIONS = ("LaunchStats", "Occupancy", "SpeedOfLight", "SchedulerStats",
            "WarpStateStats", "MemoryWorkloadAnalysis")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe", type=Path, required=True)
    p.add_argument("--ncu", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if sys.platform != "win32":
        p.error("native Windows required")
    exe = a.probe.resolve(strict=True)
    ncu = a.ncu.resolve(strict=True)
    require_window(18189)
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(("NINFER_EXPERIMENTAL_", "NINFER_PROMPT_", "NINFER_SHARED_PREFILL_")):
            env.pop(key)
    env.update({"NINFER_PROMPT_SPLITS": "0", "NINFER_PROMPT_WARP_TRACE": "1"})
    env["PATH"] = os.pathsep.join(map(str, (exe.parent, exe.parent.parent /
        "portable/backends/cuda13"))) + os.pathsep + env["PATH"]
    (out/"config.json").write_text(json.dumps({
        "probe": str(exe), "probe_sha256": digest(exe), "ncu": str(ncu),
        "contexts": [0, 126976], "width": 4096, "sections": SECTIONS,
        "clock_control": "none", "cache_control": "all",
    }, indent=2))
    results = []
    for context in (0, 126976):
        require_window(18189)
        if available_host_mib() < 6144:
            raise RuntimeError("available host RAM below 6 GiB")
        label = f"visible-{context+4096}"
        prefix = out/label
        cmd = [str(ncu), "--profile-from-start", "off", "--clock-control", "none",
               "--cache-control", "all", "--replay-mode", "kernel",
               "--kernel-name-base", "function",
               "--kernel-name", "regex:causal_attention_prompt_i8_fast_kernel",
               "--launch-count", "1", "--export", str(prefix)]
        for section in SECTIONS:
            cmd.extend(("--section", section))
        cmd.extend((str(exe), "--entry", "append", "--geometry", "d256-h24-kv4",
                    "--kv-dtype", "rk8v4", "--batch", "1", "--tokens", "4096",
                    "--context", str(context), "--execution", "eager", "--cache", "cold",
                    "--mapping", "fragmented", "--gate", "off", "--fast-prompt",
                    "--table-capacity", "196608", "--warmup", "1", "--repeat", "1", "--profile"))
        (out/f"{label}.command.json").write_text(json.dumps(cmd, indent=2))
        print(label, flush=True)
        with (out/f"{label}.log").open("xb") as f:
            sp.run(cmd, env=env, cwd=exe.parent, stdout=f, stderr=sp.STDOUT,
                   check=True, timeout=300)
        reports = [path for suffix in (".ncu-rep", ".ncu-repz")
                   if (path := prefix.with_suffix(suffix)).is_file()]
        if len(reports) != 1:
            raise RuntimeError(f"expected one NCU report, found {len(reports)}")
        report = reports[0]
        log = (out/f"{label}.log").read_text(encoding="utf-8", errors="replace")
        if f"[prompt-warp] width=4096 keys={context+4096} warps=8 splits=1" not in log:
            raise RuntimeError("expected eight-warp unsplit route not observed")
        metrics = out/f"{label}-details.csv"
        with metrics.open("xb") as f:
            sp.run([str(ncu), "--import", str(report), "--page", "details", "--csv"],
                   stdout=f, stderr=sp.PIPE, check=True, timeout=60)
        with metrics.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        if not rows or "Metric Name" not in rows[0]:
            raise RuntimeError("missing NCU metric rows")
        results.append({"context":context,"metrics_rows":len(rows),"report":str(report)})
        (out/"results.json").write_text(json.dumps(results,indent=2))
        print(results[-1],flush=True)


if __name__ == "__main__":
    main()
