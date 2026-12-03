#!/usr/bin/env python3
"""Align standalone and packed suffix passes by exact input fingerprints.

Diagnostic only: the trace synchronizes every layer and is not a speed test.
A differing fingerprint localizes the first bitwise difference, not its size
or mathematical accuracy. The native readout assertions remain independent.
"""
import argparse
from collections import Counter
import itertools
import json
from pathlib import Path


GDN_STAGES = ("input", "norm", "control-g", "control-beta", "query", "key", "value",
              "recurrent", "gate", "normalized", "output")
ATTENTION_STAGES = ("input", "norm", "query", "key", "value", "query-rope",
                    "key-rope", "gate", "attention", "gated", "output")


def load_passes(rows, stage_names):
    passes = {}
    for row in rows:
        stage = row["stage"]
        layer = row["layer"]
        hashes = row["hashes"]
        if (stage not in stage_names or layer < 0 or
                row["columns"] <= 0 or len(hashes) != row["columns"] or
                row["column_bytes"] <= 0 or
                any(not isinstance(value, str) or not value or
                    len(value) > 16 or any(c not in "0123456789abcdef" for c in value)
                    for value in hashes)):
            raise ValueError("invalid trace row")
        p = passes.setdefault(row["pass"], {
            "columns": row["columns"], "stages": {}, "sizes": {}
        })
        key = (layer, stage)
        if p["columns"] != row["columns"] or key in p["stages"]:
            raise ValueError("inconsistent or duplicate pass stage")
        p["stages"][key] = hashes
        p["sizes"][key] = row["column_bytes"]
    for p in passes.values():
        inputs = [key for key in p["stages"] if key[1] == "input"]
        if len(inputs) != 1:
            raise ValueError("pass missing unique input")
        p["input_key"] = inputs[0]
    return passes


def analyze(rows, widths, gdn=False, attention=False):
    if not 2 <= len(widths) <= 4 or any(w <= 0 for w in widths):
        raise ValueError("expected two to four positive suffix widths")
    if gdn and attention:
        raise ValueError("choose one mixer trace")
    stages = GDN_STAGES if gdn else ATTENTION_STAGES if attention else ("input", "mixer", "layer")
    passes = load_passes(rows, stages)
    packed_ids = [k for k, p in passes.items() if p["columns"] == sum(widths)]
    if len(packed_ids) != 1:
        raise ValueError("expected exactly one packed pass at requested total width")
    packed_id = packed_ids[0]
    packed = passes[packed_id]
    keys = list(packed["stages"])
    if keys[0] != packed["input_key"] or len(keys) < 3:
        raise ValueError("packed trace has no complete layer stages")
    first = keys[0][0]
    last = max(layer for layer, _ in keys)
    expected = [(first, "input")] + [
        (layer, stage) for layer in range(first, last + 1) for stage in ("mixer", "layer")
    ]
    if gdn or attention:
        expected = [(0 if gdn else first, stage) for stage in stages]
    if keys != expected:
        raise ValueError("packed trace stage order or coverage is incomplete")
    input_hashes = packed["stages"][packed["input_key"]]
    eligible = [
        k for k, p in passes.items()
        if k < packed_id and p["columns"] in widths and
        p["sizes"] == packed["sizes"] and list(p["stages"]) == keys
    ]
    matches = []
    for order in itertools.permutations(eligible, len(widths)):
        if Counter(passes[k]["columns"] for k in order) != Counter(widths):
            continue
        if list(itertools.chain.from_iterable(
                passes[k]["stages"][passes[k]["input_key"]] for k in order)) == input_hashes:
            matches.append(order)
    if len(matches) != 1:
        raise ValueError(f"expected unique input-aligned standalone passes, got {len(matches)}")
    order = matches[0]
    reports = []
    offset = 0
    for standalone_id in order:
        single = passes[standalone_id]
        width = single["columns"]
        differences = []
        for layer, stage in keys:
            a = single["stages"][(layer, stage)]
            b = packed["stages"][(layer, stage)][offset:offset + width]
            count = sum(x != y for x, y in zip(a, b, strict=True))
            if count:
                differences.append({"layer": layer, "stage": stage, "different_columns": count})
        reports.append({"standalone_pass": standalone_id, "packed_offset": offset,
                        "width": width, "first_difference": differences[0] if differences else None,
                        "different_stages": len(differences), "differences": differences})
        offset += width
    return {"packed_pass": packed_id, "columns": packed["columns"], "layers": last - first + 1,
            "aligned_by": "exact input column fingerprints", "lanes": reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--widths", type=int, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--gdn", action="store_true", help="compare layer-zero GDN intermediates")
    mode.add_argument("--attention", action="store_true", help="compare first full-attention intermediates")
    args = parser.parse_args()
    with args.trace.open(encoding="utf-8") as source:
        report = analyze([json.loads(line) for line in source], args.widths,
                         gdn=args.gdn, attention=args.attention)
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
    print(json.dumps({**report, "lanes": [
        {k: v for k, v in lane.items() if k != "differences"} for lane in report["lanes"]
    ]}, indent=2))


if __name__ == "__main__":
    main()
