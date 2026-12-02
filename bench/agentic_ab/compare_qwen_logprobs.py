#!/usr/bin/env python3
"""Reproduce the two historical greedy fixtures through the native Engine probe."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
import subprocess


FIXTURE_COMMIT = "a6854c9d9"
FIXTURES = {
    "mmq": (
        "src/ops/linear/gguf/ggml_bridge_mmq.cuh",
        "Review the matrix launch code for overflow and correctness. Explain two specific regression tests.",
        6857,
    ),
    "scheduler": (
        "src/runtime/engine/engine_core.h",
        "Review prefill scheduling and identify fairness or correctness risks. Suggest a test.",
        11502,
    ),
}


def fixture(repo, name):
    source, question, _ = FIXTURES[name]
    code = subprocess.check_output(
        ["git", "-C", str(repo), "show", f"{FIXTURE_COMMIT}:{source}"], encoding="utf-8"
    )
    if name == "scheduler":
        position = code.index("void run_prefill_batch")
        code = code[max(0, position - 28000):position + 28000]
    return f"{question}\n\n{code[:56000]}\n\nAnalysis:".encode("utf-8")


def read_trace(path, expected_prompt):
    lines = path.read_text(encoding="utf-8").splitlines()
    if lines[:2] != [f"prompt {expected_prompt}", "run 0 0"] or len(lines) < 5:
        raise ValueError(f"{path}: wrong prompt length or trace header")
    plain = [int(token) for token in lines[2].split()]
    traced = [int(token) for token in lines[4].split()]
    if len(plain) != 256 or plain != traced:
        raise ValueError(f"{path}: generation changed when collecting logprobs")
    if lines[3] != "run 1 256" or len(lines) != 261:
        raise ValueError(f"{path}: logprob rows are incomplete")
    logprobs = []
    for token, line in zip(traced, lines[5:], strict=True):
        prefix, index, probability, *top = line.split()
        if prefix != "lp" or int(index) != token:
            raise ValueError(f"{path}: logprob row is not aligned with generated tokens")
        candidates = [entry.split(":", 1) for entry in top]
        logprobs.append({"id": token, "logprob": float(probability),
                         "top": {int(i): float(p) for i, p in candidates}})
    return plain, logprobs


def compare(first, second):
    first_ids, first_prob = first
    second_ids, second_prob = second
    mismatch = next((i for i, (a, b) in enumerate(zip(first_ids, second_ids, strict=True))
                     if a != b), None)
    if mismatch is None:
        return {"first_mismatch": None}
    return {"first_mismatch": mismatch + 1, "control": first_prob[mismatch],
            "candidate": second_prob[mismatch]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", required=True, type=Path)
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--host-cache-mib", type=int, default=24576)
    parser.add_argument("--fixture", choices=tuple(FIXTURES), action="append")
    args = parser.parse_args()
    if args.host_cache_mib < 0:
        parser.error("--host-cache-mib must be nonnegative")
    probe, artifact = args.probe.resolve(strict=True), args.artifact.resolve(strict=True)
    repo = Path(__file__).resolve().parents[2]
    args.out.mkdir(parents=True, exist_ok=False)
    git_revision = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", FIXTURE_COMMIT], text=True
    ).strip()
    report = {"fixture_revision": git_revision, "host_cache_mib": args.host_cache_mib,
              "settings": {"seed": 42, "logical_context": 196608, "physical_kv": 227008, "ngram": 0},
              "fixtures": {}}
    for name in dict.fromkeys(args.fixture or FIXTURES):
        raw = fixture(repo, name)
        prompt = args.out / f"{name}.txt"
        prompt.write_bytes(raw)
        row = report["fixtures"][name] = {"sha256": hashlib.sha256(raw).hexdigest(),
                                          "comparisons": {}}
        traces = {}
        for width in (0, 5, 7):
            output = (args.out / f"{name}-k{width}.txt").resolve()
            cmd = [str(probe), str(artifact), str(width), str(prompt.resolve()),
                   str(output), str(args.host_cache_mib)]
            with (args.out / f"{name}-k{width}.log").open("x", encoding="utf-8") as log:
                subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=180)
            traces[width] = read_trace(output, FIXTURES[name][2])
        for a, b in itertools.combinations(traces, 2):
            row["comparisons"][f"k{a}_vs_k{b}"] = compare(traces[a], traces[b])
    (args.out / "comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
