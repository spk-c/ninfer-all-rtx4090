"""Generate the standalone Q8 unroll probe overlay; do not modify product code."""
import argparse
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = "constexpr int kGroupUnroll = kHidden <= 6144 ? kGroups : 12;"
REPLACEMENT = """constexpr int kGroupUnroll = Schedule::kProbeUnroll > 0
        ? Schedule::kProbeUnroll : (kHidden <= 6144 ? kGroups : 12);"""


def prepare(source, destination):
    original = source.read_bytes()
    text = original.decode("utf-8")
    if text.count(ORIGINAL) != 1:
        raise ValueError("the pinned unroll declaration was changed")
    result = text.replace(ORIGINAL, REPLACEMENT)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as file:
        file.write(result.encode("utf-8"))
    return hashlib.sha256(original).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    digest = prepare(ROOT / "src/ops/linear/q8/q8_ksplit_mma.cuh",
                     args.out / "q8_ksplit_unroll_probe.cuh")
    print("original header sha256:", digest)


if __name__ == "__main__":
    main()
