"""Native Windows: counterbalanced auto-KV graph reservation qualification."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import subprocess as sp
import sys
import time
from urllib.request import Request, urlopen

from adaptive_replay import TASKS, ENGINE_KEYS, require_window, summarize_gpu, arg_value
from graph_budget_startup import arguments, validate, MIB
from scored_metrics import read_jsonl, join

PROMPT = 195584
OUTPUT = 1024
TERMINALS = {"request_done", "request_error", "request_rejected"}


def available_host_mib():
    import ctypes
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
            (name, ctypes.c_uint64) for name in
            ("total_phys", "avail_phys", "total_page", "avail_page",
             "total_virtual", "avail_virtual", "avail_extended_virtual")]
    status = Status()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx failed")
    return status.avail_phys / MIB


def require_host_headroom(available_mib, host_mib, reserve_mib=4096):
    if available_mib < host_mib + reserve_mib:
        raise RuntimeError(f"host RAM below cache plus reserve: {available_mib:.0f} MiB < "
                           f"{host_mib + reserve_mib} MiB")


def replay_arguments(base, *, port, journal, allowance, host_mib, candidate_headroom):
    launch = arguments(base, port=port, journal=journal, allowance=allowance,
                       automatic=True, host_mib=host_mib, capacity=PROMPT+OUTPUT)
    if allowance and candidate_headroom is not None:
        arg_value(launch, "--kv-headroom-mib")
        launch[launch.index("--kv-headroom-mib")+1] = str(candidate_headroom)
    return launch


def near_limit(port, model, tokens, seed):
    body = {"model": model, "prompt": tokens, "n_predict": OUTPUT,
            "return_tokens": True, "ignore_eos": True, "cache_prompt": True,
            "temperature": 0, "top_k": 1, "presence_penalty": 0,
            "frequency_penalty": 0, "seed": seed,
            "response_fields": ["tokens", "tokens_predicted", "tokens_evaluated",
                                "tokens_cached", "stop_type", "timings"]}
    begin = time.monotonic()
    with urlopen(Request(f"http://127.0.0.1:{port}/completion",
                         data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}),
                 timeout=300) as response:
        result = json.load(response)
    if (result["tokens_evaluated"] != PROMPT or result["tokens_predicted"] != OUTPUT
            or len(result["tokens"]) != OUTPUT or result["stop_type"] != "limit"):
        raise ValueError(f"near-limit token/finish mismatch: {result.keys()}")
    return {"seed": seed, "wall_s": time.monotonic() - begin,
            "output_sha256": hashlib.sha256(json.dumps(result["tokens"]).encode()).hexdigest(),
            "prompt_tokens": result["tokens_evaluated"], "output_tokens": result["tokens_predicted"],
            "cached_tokens": result["tokens_cached"], "timings": result["timings"]}


def run_arm(root, cfg, directory, ref, tokens, args, allowance, seed):
    directory.mkdir()
    journal = directory / "journal.jsonl"
    launch = replay_arguments(cfg["Arguments"], port=args.port, journal=journal,
                              allowance=allowance, host_mib=args.host_mib,
                              candidate_headroom=args.candidate_headroom)
    auto_cap = getattr(args, "auto_host_cap_mib", None)
    if auto_cap is not None:
        if auto_cap != args.host_mib:
            raise ValueError("auto host cap must match the budget used for the pre-start guard")
        launch[launch.index("--host-cache-mib")+1] = "auto"
        launch.extend(("--host-cache-max-mib", str(auto_cap), "--host-cache-reserve-mib", "6144"))
    model = arg_value(launch, "--model-id")
    exe = Path(cfg["Executable"]).resolve(strict=True)
    require_window(args.port)
    (directory / "launch.json").write_text(json.dumps([str(exe), *launch], indent=2))
    fields = ("timestamp,temperature.gpu,clocks.current.sm,clocks.current.memory,"
              "power.limit,power.draw,memory.used,memory.free,utilization.gpu")
    host_before = available_host_mib()
    require_host_headroom(host_before, args.host_mib)
    row = {"allowance": allowance, "seed": seed, "near_limit": [],
           "host_available_before_mib": host_before,
           "configured_headroom_mib": int(arg_value(launch, "--kv-headroom-mib"))}
    with (directory / "server.log").open("xb") as log, (directory / "gpu.csv").open("xb") as gpu:
        monitor = sp.Popen(["nvidia-smi", "--query-gpu=" + fields, "--format=csv", "-lms", "250"],
                           stdout=gpu, stderr=sp.STDOUT, creationflags=sp.CREATE_NO_WINDOW)
        proc = None
        try:
            proc = sp.Popen([str(exe), *launch], cwd=exe.parent, stdout=log,
                            stderr=sp.STDOUT, creationflags=sp.CREATE_NO_WINDOW)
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
                raise RuntimeError("server not ready")
            start = read_jsonl(journal)[0]
            resolved_host_mib = start["memory"]["host_cache_budget_bytes"] / MIB
            if auto_cap is not None and not 0 < resolved_host_mib <= auto_cap:
                raise ValueError("auto host cache budget is outside its requested cap")
            row["resolved_host_mib"] = resolved_host_mib
            row["startup"] = validate(start, allowance=allowance, automatic=True,
                                      capacity=PROMPT+OUTPUT,
                                      host_mib=resolved_host_mib if auto_cap is not None else args.host_mib)
            row["engine"] = {key: start["engine"][key] for key in ENGINE_KEYS if key != "kv_capacity"}
            if start["memory"]["kv_capacity_headroom_bytes"] != row["configured_headroom_mib"] * MIB:
                raise ValueError("effective KV headroom differs")
            row["host_available_after_startup_mib"] = available_host_mib()
            if auto_cap is None and row["host_available_after_startup_mib"] < 2048:
                raise RuntimeError("available host RAM below 2 GiB after startup")
            if auto_cap is not None and row["host_available_after_startup_mib"] < 4096:
                raise RuntimeError("available host RAM below 4 GiB after auto-cache startup")
            row["host_available_checkpoints_mib"] = [row["host_available_after_startup_mib"]]
            if row["startup"]["startup_free_mib"] < 512:
                raise ValueError("startup headroom below 512 MiB screening floor")
            # Two branches share 64K tokens, then diverge. Return to A to test
            # recovery under physical KV pressure. Unique seeds permit exact joins.
            for i, name in enumerate(("A", "B", "A-return")):
                print(f"{directory.name}: near-limit {name}", flush=True)
                result = near_limit(args.port, model, tokens[1 if name == "B" else 0], seed + i)
                row["near_limit"].append(result | {"branch": name})
                row["host_available_checkpoints_mib"].append(available_host_mib())
                (directory / "progress.json").write_text(json.dumps(row, indent=2))
                floor = 4096 if auto_cap is not None else 2048
                if row["host_available_checkpoints_mib"][-1] < floor:
                    raise RuntimeError(f"available host RAM below {floor} MiB after long request")
            if proc.poll() is not None:
                raise RuntimeError("server died after long requests")
            print(f"{directory.name}: scored coding", flush=True)
            scores = directory / "scores"
            cmd = [sys.executable, "-u", str(root / "bench/agentic_ab/scored_replay.py"),
                   "--port", str(args.port), "--out", str(scores), "--reference", str(ref),
                   "--seed", str(seed + 100), "--model-id", model]
            for task in TASKS:
                cmd.extend(("--task", task))
            with (directory / "replay.log").open("xb") as replay:
                status = sp.run(cmd, stdout=replay, stderr=sp.STDOUT, timeout=360).returncode
            if proc.poll() is not None:
                raise RuntimeError("server died during coding")
            row["host_available_checkpoints_mib"].append(available_host_mib())
            (directory / "progress.json").write_text(json.dumps(row, indent=2))
            floor = 4096 if auto_cap is not None else 2048
            if row["host_available_checkpoints_mib"][-1] < floor:
                raise RuntimeError(f"available host RAM below {floor} MiB after coding")
            events = read_jsonl(journal)
            raw = {item["seed"]: item for item in row["near_limit"]}
            raw_events = {}
            scored_events = []
            for event in events:
                if event["event"] in TERMINALS:
                    req_seed = event["request"]["sampling"].get("seed")
                    if req_seed in raw:
                        if req_seed in raw_events or event["event"] != "request_done":
                            raise ValueError("near-limit journal failure")
                        raw_events[req_seed] = event
                        continue
                scored_events.append(event)
            if set(raw_events) != set(raw):
                raise ValueError("incomplete near-limit journal")
            for key, result in raw.items():
                event = raw_events[key]
                r = event["result"]
                if r["prompt_tokens"] != PROMPT or r["completion_tokens"] != OUTPUT:
                    raise ValueError("near-limit server token count mismatch")
                result["computed_prefill_tokens"] = r["computed_prefill_tokens"]
                result["prefix_cache_hit_tokens"] = r["prefix_cache_hit_tokens"]
                result["restored_host_bytes"] = (event.get("materialization") or {}).get("restored_host_bytes")
                result["server_timings_s"] = event["timings_seconds"]
            m = join(read_jsonl(scores / "client.jsonl"), scored_events,
                     read_jsonl(scores / "scores.jsonl"))
            (directory / "metrics.json").write_text(json.dumps(m, indent=2))
            row["coding"] = {k: m[k] for k in ("correct_tasks", "tasks", "requests",
                                                "completed_requests", "sums")}
            row["coding"]["wall_s"] = sum(t["wall_s"] for t in m["task_scores"])
            row["coding"]["status"] = status
            row["pass"] = (status == 0 and m["correct_tasks"] == len(TASKS)
                           and m["tasks"] == len(TASKS) and m["requests"] > 0
                           and m["requests"] == m["completed_requests"])
        finally:
            for process in (proc, monitor):
                if process is not None and process.poll() is None:
                    process.terminate()
                    process.wait(timeout=20)
    row["gpu"] = summarize_gpu(directory / "gpu.csv")
    with (directory / "gpu.csv").open(encoding="utf-8-sig", newline="") as stream:
        free = []
        for sample in csv.DictReader(stream, skipinitialspace=True):
            try:
                free.append(float(sample["memory.free [MiB]"].split()[0]))
            except (KeyError, ValueError, IndexError, AttributeError):
                continue
    row["minimum_board_free_mib"] = min(free) if free else None
    logtext = (directory / "server.log").read_text(encoding="utf-8", errors="replace").lower()
    row["fatal_diagnostics"] = [s for s in ("fatal ", "cuda_error", "out of memory",
                                           "cuda error", "invariant failure") if s in logtext]
    row["pass"] &= not row["fatal_diagnostics"]
    (directory / "result.json").write_text(json.dumps(row, indent=2))
    return row


def compare(control, candidate):
    if not control["pass"] or not candidate["pass"] or control["engine"] != candidate["engine"]:
        return {"qualified": False, "reason": "arm failure or effective engine mismatch"}
    if any(len(arm["near_limit"]) != 3 for arm in (control, candidate)):
        return {"qualified": False, "reason": "incomplete branch coverage"}
    same = [a["branch"] == b["branch"] and a["seed"] == b["seed"]
            and a["output_sha256"] == b["output_sha256"]
            for a, b in zip(control["near_limit"], candidate["near_limit"])]
    return {"qualified": len(same) == 3 and all(same), "same_token_outputs": same,
            "physical_kv_delta": candidate["startup"]["kv_capacity"] - control["startup"]["kv_capacity"],
            "near_limit_wall_change_pct": [
                100 * (b["wall_s"] / a["wall_s"] - 1)
                for a, b in zip(control["near_limit"], candidate["near_limit"])],
            "coding_wall_change_pct": 100 * (candidate["coding"]["wall_s"] / control["coding"]["wall_s"] - 1)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--launcher", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--port", type=int, default=18189)
    p.add_argument("--host-mib", type=int, default=8192, choices=(8192, 12288, 24576))
    p.add_argument("--pairs", type=int, default=2, choices=(1, 2, 3))
    p.add_argument("--candidate-mib", type=int, default=256, choices=(256, 384, 512))
    p.add_argument("--minimum-board-free-mib", type=int, default=768)
    p.add_argument("--candidate-headroom", type=int, choices=(1024, 1536, 1664, 1792, 2048))
    args = p.parse_args()
    if sys.platform != "win32" or not 1024 <= args.port <= 65535:
        p.error("native Windows and unprivileged loopback port required")
    root = Path(__file__).resolve().parents[2]
    cfg = json.loads(args.launcher.resolve(strict=True).read_text(encoding="utf-8-sig"))
    exe = Path(cfg["Executable"]).resolve(strict=True)
    from roadmap_build_replay import binary_manifest
    frozen = binary_manifest(exe)
    require_host_headroom(available_host_mib(), args.host_mib)
    ref = args.reference.resolve(strict=True)
    corpus = [int(x) for x in (root / "bench/fixtures/bench_corpus.ids").read_text().split()]
    if len(corpus) < 16:
        raise ValueError("token corpus too short")
    a = [corpus[i % len(corpus)] for i in range(PROMPT)]
    b = a[:65536] + [corpus[(i + 17) % len(corpus)] for i in range(65536, PROMPT)]
    require_window(args.port)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "config.json").write_text(json.dumps({
        "launcher_sha256": hashlib.sha256(args.launcher.read_bytes()).hexdigest(),
        "reference_sha256": hashlib.sha256(ref.read_bytes()).hexdigest(),
        "binary_sha256": frozen,
        "prompt": PROMPT, "output": OUTPUT, "host_mib": args.host_mib,
        "pairs": args.pairs, "candidate_mib": args.candidate_mib,
        "candidate_headroom_mib": args.candidate_headroom,
        "minimum_board_free_mib": args.minimum_board_free_mib, "prompt_hashes": [
            hashlib.sha256(json.dumps(t).encode()).hexdigest() for t in (a, b)],
    }, indent=2))
    pairs = []
    for rep in range(args.pairs):
        pair = {"rep": rep}
        pairs.append(pair)
        try:
            for allowance in ((0, args.candidate_mib) if rep % 2 == 0 else (args.candidate_mib, 0)):
                if binary_manifest(exe) != frozen:
                    raise RuntimeError("frozen graph-screen binary changed")
                print(f"pair {rep}: allowance {allowance}", flush=True)
                pair[str(allowance)] = run_arm(root, cfg, out / f"{rep}-{allowance}", ref,
                                               (a, b), args, allowance, 500000 + rep * 10000)
                if binary_manifest(exe) != frozen:
                    raise RuntimeError("frozen graph-screen binary changed during arm")
            candidate = pair[str(args.candidate_mib)]
            pair.update(compare(pair["0"], candidate))
            free = candidate["minimum_board_free_mib"]
            pair["board_headroom_pass"] = free is not None and free >= args.minimum_board_free_mib
            control_free = pair["0"]["minimum_board_free_mib"]
            pair["control_board_headroom_pass"] = (
                control_free is not None and control_free >= args.minimum_board_free_mib)
            pair["both_board_headroom_pass"] = (
                pair["board_headroom_pass"] and pair["control_board_headroom_pass"])
            pair["graph_observation_pass"] = all(pair[str(a)]["startup"]["within_allowance"]
                                                  for a in (0, args.candidate_mib))
            pair["release_screen_pass"] = bool(pair["qualified"] and pair["board_headroom_pass"]
                and pair["graph_observation_pass"]
                and pair["coding_wall_change_pct"] <= 2
                and max(pair["near_limit_wall_change_pct"]) <= 2)
        except (RuntimeError, ValueError, OSError, sp.SubprocessError) as exc:
            pair["error"] = str(exc)
            pair["release_screen_pass"] = False
            print("screen aborted:", str(exc), flush=True)
            break
        finally:
            (out / "pairs.json").write_text(json.dumps(pairs, indent=2))
    qualified = [pair for pair in pairs if pair.get("qualified")]
    summary = {"valid_pairs": len(qualified), "expected_pairs": args.pairs,
               "release_screen_pairs": sum(bool(x.get("release_screen_pass")) for x in pairs),
               "median_coding_wall_change_pct": statistics.median(
                   x["coding_wall_change_pct"] for x in qualified) if qualified else None}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary), flush=True)
    return 0 if summary["release_screen_pairs"] == args.pairs else 1


if __name__ == "__main__":
    raise SystemExit(main())
