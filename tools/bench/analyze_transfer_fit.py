"""Offline transfer-model screen. Does not write runtime presets.

Compare the existing fitted roofline with nonnegative additive and partially
overlapping latency/bandwidth terms, preserving the original validation split.
NumPy is only required by this optional analysis tool.
"""
import argparse
import itertools
import json
import math
from pathlib import Path

import numpy as np


def read_points(path, direction):
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = [r for r in data["transfer"]["measurements"] if r["direction"] == direction]
    x = np.array([[1., r["copy_operations"], r["payload_bytes"] / 2**20] for r in rows])
    y = np.array([r["timing"]["median_ns"] for r in rows])
    hold = np.array([r["validation"] for r in rows], dtype=bool)
    if not len(rows) or not np.any(hold) or not np.any(~hold):
        raise ValueError("need both training and validation points")
    if np.any(~np.isfinite(y)) or np.any(y <= 0):
        raise ValueError("invalid measured timings")
    return x, y, hold, data["transfer"]["fits"][direction]


def nnls3(x, y):
    """Enumerate active sets for three coefficients, relative-error objective."""
    a = x / y[:, None]
    b = np.ones(len(y))
    best = (float("inf"), np.zeros(3))
    for n in range(1, 4):
        for cols in itertools.combinations(range(3), n):
            c = np.linalg.lstsq(a[:, cols], b, rcond=None)[0]
            if np.any(c < 0):
                continue
            v = np.zeros(3)
            v[list(cols)] = c
            error = float(np.sum((a @ v - b) ** 2))
            if error < best[0]:
                best = (error, v)
    return best[1]


def prediction(x, c, overlap):
    latency = x[:, :2] @ c[:2]
    bandwidth = x[:, 2] * c[2]
    return np.maximum(latency, bandwidth) + overlap * np.minimum(latency, bandwidth)


def fit(x, y, overlap, initial):
    # Deterministic coordinate descent, including zero and several initial
    # scales. No held-out measurements enter the objective.
    def loss(c):
        return float(np.mean((prediction(x, c, overlap) / y - 1) ** 2))

    best = (float("inf"), initial)
    scale = np.maximum(initial, [1000., 1000., 1000.])
    for start in (initial, nnls3(x, y), scale * .25, scale, scale * 2):
        c = start.copy()
        step = scale.copy()
        score = loss(c)
        for _ in range(32):
            changed = False
            for i in range(3):
                for sign in (-1, 1):
                    trial = c.copy()
                    trial[i] = max(0., trial[i] + sign * step[i])
                    value = loss(trial)
                    if value < score:
                        c, score = trial, value
                        changed = True
            if not changed:
                step *= .5
        if score < best[0]:
            best = (score, c)
    return best


def metrics(y, pred):
    relative = np.sort(np.abs(pred / y - 1))
    # Nearest-rank p95, plus significant pairwise ordering violations.
    order = 0
    pairs = 0
    for i, j in itertools.combinations(range(len(y)), 2):
        if abs(y[i] - y[j]) / max(y[i], y[j]) > .20:
            pairs += 1
            if (y[i] - y[j]) * (pred[i] - pred[j]) < 0:
                order += 1
    return {"p95": float(relative[math.ceil(.95 * len(y)) - 1]),
            "median": float(np.median(relative)), "ordering_failures": order,
            "ordering_pairs": pairs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    reports = []
    for direction in ("d2d", "h2d", "d2h"):
        points = [read_points(p, direction) for p in args.reports]
        for i, (x, y, hold, original) in enumerate(points):
            c = np.array([r["floating"] for r in original["coefficients"]])
            c[2] *= 2**20
            variants = [("original", 0., c), ("additive", 1., nnls3(x[~hold], y[~hold]))]
            # Select overlap on the training objective only.
            fits = [(o, *fit(x[~hold], y[~hold], o, c))
                    for o in (0., .25, .5, .75, 1.)]
            overlap, _, coeff = min(fits, key=lambda a: a[1])
            variants.append(("overlap", overlap, coeff))
            for name, o, coeff in variants:
                entry = {"direction": direction, "training_report": str(args.reports[i]),
                         "model": name, "overlap": o, "coefficients_ns_per_mib": coeff.tolist(),
                         "training": metrics(y[~hold], prediction(x[~hold], coeff, o)),
                         "validation": []}
                for p, (xx, yy, hh, _) in zip(args.reports, points):
                    entry["validation"].append({"report": str(p),
                       **metrics(yy[hh], prediction(xx[hh], coeff, o))})
                reports.append(entry)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(reports, out, indent=2)
    for r in reports:
        if r["direction"] == "d2d":
            print(r["model"], r["overlap"], "train", round(r["training"]["p95"]*100, 2),
                  "heldout", [round(v["p95"]*100, 2) for v in r["validation"]],
                  "ordering", [v["ordering_failures"] for v in r["validation"]])


if __name__ == "__main__":
    main()
