"""Isolated Windows graph reservation screen: startup only, no default changes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys
import time
from urllib.request import urlopen

from adaptive_replay import arg_value, arm_arguments, require_window

ALLOWANCES = (0, 256, 128)
MIB = 1 << 20


def arguments(base, *, port, journal, allowance, automatic, host_mib, capacity):
    if "--cuda-graph-allowance-mib" in base or "--no-cuda-graph" in base:
        raise ValueError("use an unmodified graph-enabled control")
    if automatic:
        if arg_value(base, "--kv-capacity") != "auto":
            raise ValueError("automatic screen needs the original auto launcher")
        # Validate control with the same helper, then restore automatic capacity/headroom.
        args = arm_arguments(base, adaptive=False, host_mib=host_mib,
                             kv_capacity=capacity, port=port, journal=journal)
        args[args.index("--kv-capacity") + 1] = "auto"
        if "--kv-headroom-mib" in base:
            args.extend(("--kv-headroom-mib", arg_value(base, "--kv-headroom-mib")))
    else:
        args = arm_arguments(base, adaptive=False, host_mib=host_mib,
                             kv_capacity=capacity, port=port, journal=journal)
    if allowance:
        args.extend(("--cuda-graph-allowance-mib", str(allowance)))
    return args


def validate(start, *, allowance, automatic, capacity, host_mib):
    e, m = start["engine"], start["memory"]
    if (e["max_context"] != capacity or e["mtp_policy"] != "fixed"
            or e["speculative_backend"] != "dflash2" or not e["cuda_graph"]
            or m["host_cache_budget_bytes"] != host_mib * MIB
            or e["kv_capacity"] < capacity
            or (not automatic and e["kv_capacity"] != capacity)):
        raise ValueError("effective graph or KV configuration differs")
    expected = allowance * MIB
    if allowance and m["cuda_graph_allowance_bytes"] != expected:
        raise ValueError("effective graph allowance differs")
    measured = m["cuda_graph_measured_bytes"]
    before, after = m["cuda_graph_free_before_bytes"], m["cuda_graph_free_after_bytes"]
    valid_observation = measured is not None and after > 0 and before > after
    return {
        "allowance_mib": m["cuda_graph_allowance_bytes"] / MIB,
        "measured_mib": measured / MIB if measured is not None else None,
        "free_before_mib": before / MIB,
        "free_after_mib": after / MIB,
        "kv_capacity": e["kv_capacity"], "kv_capacity_mode": e["kv_capacity_mode"],
        "kv_payload_mib": m["kv_payload_bytes"] / MIB,
        "startup_free_mib": m["available_after_startup_bytes"] / MIB,
        "runtime_reservation_mib": m["runtime_reservation_bytes"] / MIB,
        "measurement_valid": valid_observation,
        "within_allowance": bool(valid_observation and measured <= m["cuda_graph_allowance_bytes"]),
    }


def run(args, cfg, directory, allowance, automatic):
    directory.mkdir()
    journal = directory / "journal.jsonl"
    launch = arguments(cfg["Arguments"], port=args.port, journal=journal, allowance=allowance,
                       automatic=automatic, host_mib=args.host_mib, capacity=args.capacity)
    require_window(args.port)
    exe = Path(cfg["Executable"]).resolve(strict=True)
    with (directory / "server.log").open("xb") as log:
        proc = sp.Popen([str(exe), *launch], cwd=exe.parent, stdout=log, stderr=sp.STDOUT,
                        creationflags=sp.CREATE_NO_WINDOW)
        try:
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline and proc.poll() is None:
                try:
                    with urlopen(f"http://127.0.0.1:{args.port}/health", timeout=1) as resp:
                        if json.load(resp).get("status") == "ok":
                            break
                except (OSError, ValueError):
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError(f"server not ready: {directory}")
            with journal.open(encoding="utf-8") as file:
                start = json.loads(next(file))
            result = validate(start, allowance=allowance, automatic=automatic,
                              capacity=args.capacity, host_mib=args.host_mib)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=20)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18189)
    parser.add_argument("--capacity", type=int, default=196608)
    parser.add_argument("--host-mib", type=int, default=8192)
    args = parser.parse_args()
    if sys.platform != "win32" or not 1024 <= args.port <= 65535:
        parser.error("native Windows and an unprivileged loopback port required")
    launcher = args.launcher.resolve(strict=True)
    cfg = json.loads(launcher.read_text(encoding="utf-8-sig"))
    require_window(args.port)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "config.json").write_text(json.dumps({
        "launcher_sha256": hashlib.sha256(launcher.read_bytes()).hexdigest(),
        "capacity": args.capacity, "host_mib": args.host_mib, "allowances": ALLOWANCES,
    }, indent=2))
    rows = []
    for automatic in (False, True):
        for allowance in ALLOWANCES:
            name = f"{'auto' if automatic else 'explicit'}-{allowance}"
            print(name, flush=True)
            row = {"name": name, "automatic": automatic, "requested_mib": allowance}
            rows.append(row)
            try:
                row.update(run(args, cfg, args.out / name, allowance, automatic))
            except Exception as exc:
                row["error"] = str(exc)
            finally:
                (args.out / "results.json").write_text(json.dumps(rows, indent=2))
            print(json.dumps(row), flush=True)
    return 0 if all(row.get("within_allowance") for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
