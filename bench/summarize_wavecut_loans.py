"""Summarize paired long-context HTTP JSONL runs of the Qwen4 workspace-loan experiment."""
import argparse
import json
import math
import statistics
from pathlib import Path


def load(path, repetitions):
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    starts = [r for r in records if r["type"] == "startup"]
    if len(starts) != 1 or any(r["type"] == "error" for r in records):
        raise ValueError(f"{path}: missing startup or recorded failure")
    quality = [r for r in records if r["type"] == "quality"]
    if len(quality) != 3 or {r["task"] for r in quality} != {0, 1, 2}:
        raise ValueError(f"{path}: incomplete or duplicate quality tasks")
    quality_outputs = {}
    for r in quality:
        choices = r["choices"]
        if len(choices) != 1 or choices[0]["finish_reason"] != "stop":
            raise ValueError(f"{path}: unfinished quality task {r['task']}")
        quality_outputs[r["task"]] = choices[0]["message"]
    groups = {}
    for r in records:
        if r["type"] != "perf" or r["warmup"]:
            continue
        usage, timings = r["usage"], r["timings"]
        n, rep = usage["prompt_tokens"], r["rep"]
        if (usage["completion_tokens"] <= 0 or r["finish"] != "length"
                or timings["prompt_n"] != n or timings["cache_n"] != 0
                or timings["predicted_n"] != usage["completion_tokens"]):
            raise ValueError(f"{path}: incomparable request {n}/{rep}")
        if not r["gpu_samples"] or any(
                len(sample) < 3 or not all(math.isfinite(v) and v >= 0 for v in sample[1:3])
                for sample in r["gpu_samples"]):
            raise ValueError(f"{path}: missing or invalid GPU samples {n}/{rep}")
        for key in ("prompt_per_second", "predicted_per_second"):
            if not math.isfinite(timings[key]) or timings[key] <= 0:
                raise ValueError(f"{path}: invalid timing {n}/{rep}")
        group = groups.setdefault(n, {})
        if rep in group:
            raise ValueError(f"{path}: duplicate repetition {n}/{rep}")
        group[rep] = r
    if not groups or any(set(g) != set(range(1, repetitions + 1)) for g in groups.values()):
        raise ValueError(f"{path}: missing measured repetitions")
    return starts[0], groups, quality_outputs


def summarize(path, reference, repetitions, minimum_saving, maximum_loss,
              minimum_free=0, ignore_memory_saving=False):
    startup, rows, quality = load(path, repetitions)
    base_start, base_rows, base_quality = reference
    if startup["args"] != base_start["args"]:
        raise ValueError(f"{path}: different server arguments")
    if set(rows) != set(base_rows):
        raise ValueError(f"{path}: different prompt token counts")
    contexts = []
    matches = total = 0
    peak = base_peak = 0
    free = base_free = math.inf
    for n in sorted(rows):
        candidate = list(rows[n].values())
        baseline = list(base_rows[n].values())
        for rep, r in rows[n].items():
            b = base_rows[n][rep]
            if r["usage"]["completion_tokens"] != b["usage"]["completion_tokens"]:
                raise ValueError(f"{path}: different generated token counts {n}/{rep}")
            total += 1
            matches += r["sha256"] == b["sha256"]
        def median(records, key):
            return statistics.median(r["timings"][key] for r in records)
        pp = median(candidate, "prompt_per_second")
        tg = median(candidate, "predicted_per_second")
        context_peak = max(s[1] for r in candidate for s in r["gpu_samples"])
        context_base_peak = max(s[1] for r in baseline for s in r["gpu_samples"])
        context_free = min(s[2] for r in candidate for s in r["gpu_samples"])
        context_base_free = min(s[2] for r in baseline for s in r["gpu_samples"])
        peak, base_peak = max(peak, context_peak), max(base_peak, context_base_peak)
        free, base_free = min(free, context_free), min(base_free, context_base_free)
        contexts.append({"prompt_tokens": n, "prefill_tok_s": pp, "decode_tok_s": tg,
                         "sampled_peak_mib": context_peak, "baseline_sampled_peak_mib": context_base_peak,
                         "minimum_free_mib": context_free, "baseline_minimum_free_mib": context_base_free,
                         "prefill_delta_pct": 100 * (pp / median(baseline, "prompt_per_second") - 1),
                         "decode_delta_pct": 100 * (tg / median(baseline, "predicted_per_second") - 1)})
    startup_used = startup["gpu"][0]
    saving = base_peak - peak
    quality_matches = sum(quality[task] == base_quality[task] for task in quality)
    pressure_ok = min(free, base_free) >= minimum_free
    savings_ok = ignore_memory_saving or saving >= minimum_saving
    eligible = (matches == total and quality_matches == len(quality) and savings_ok and pressure_ok
                and all(c["decode_delta_pct"] >= -maximum_loss
                        and c["prefill_delta_pct"] >= -maximum_loss for c in contexts))
    return {"case": path.stem, "startup_mib": startup_used,
            "startup_saving_mib": base_start["gpu"][0] - startup_used,
            "sampled_peak_mib": peak, "sampled_peak_saving_mib": saving,
            "minimum_free_mib": free, "baseline_minimum_free_mib": base_free,
            "passes_memory_pressure_screen": pressure_ok,
            "matching_output_hashes": matches, "measured_requests": total,
            "matching_quality_outputs": quality_matches, "quality_tasks": len(quality),
            "passes_screen": eligible, "contexts": contexts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidates", type=Path, nargs="+")
    parser.add_argument("--repetitions", type=int, default=2)
    parser.add_argument("--minimum-saving-mib", type=float, default=1024)
    parser.add_argument("--maximum-loss-pct", type=float, default=3)
    parser.add_argument("--minimum-free-mib", type=float, default=0,
                        help="Reject the screening result if either run sampled less free GPU memory")
    parser.add_argument("--ignore-memory-saving", action="store_true",
                        help="Screen throughput-only experiments without a memory-savings requirement")
    args = parser.parse_args()
    if args.repetitions < 1 or not all(math.isfinite(v) and v >= 0 for v in
            (args.minimum_saving_mib, args.maximum_loss_pct, args.minimum_free_mib)):
        parser.error("invalid screen thresholds")
    try:
        baseline = load(args.baseline, args.repetitions)
        results = [summarize(path, baseline, args.repetitions, args.minimum_saving_mib,
                             args.maximum_loss_pct, args.minimum_free_mib,
                             args.ignore_memory_saving) for path in args.candidates]
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f"invalid benchmark evidence: {exc}\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
