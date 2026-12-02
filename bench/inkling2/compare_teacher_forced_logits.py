"""Compare two raw little-endian BF16 teacher-forced logit files without executing model output."""
import argparse
import array
import hashlib
import json
import math
import struct
import sys
from pathlib import Path


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path, vocab):
    words = array.array("H")
    words.frombytes(path.read_bytes())
    if sys.byteorder != "little":
        words.byteswap()
    if not words or len(words) % vocab:
        raise ValueError(f"{path}: invalid BF16 shape")
    result = [struct.unpack("<f", struct.pack("<I", word << 16))[0] for word in words]
    if not all(map(math.isfinite, result)):
        raise ValueError(f"{path}: nonfinite logits")
    return result


def compare(control, candidate, vocab, domain):
    if not 2 <= domain <= vocab:
        raise ValueError("invalid vocabulary/domain")
    a, b = read(control, vocab), read(candidate, vocab)
    if len(a) != len(b):
        raise ValueError("different logit file shapes")
    rows = []
    for pos in range(len(a) // vocab):
        x = a[pos*vocab:pos*vocab+domain]
        y = b[pos*vocab:pos*vocab+domain]
        top = sorted(range(domain), key=x.__getitem__, reverse=True)[:5]
        new = sorted(range(domain), key=y.__getitem__, reverse=True)[:5]
        delta = [v-u for u, v in zip(x, y, strict=True)]
        norm = sum(v*v for v in x)
        if not norm:
            raise ValueError("zero reference norm")
        mx, my = max(x), max(y)
        zx = math.log(sum(math.exp(v-mx) for v in x))
        zy = math.log(sum(math.exp(v-my) for v in y))
        kl = sum(math.exp(u-mx-zx)*((u-mx-zx)-(v-my-zy))
                 for u, v in zip(x, y, strict=True))
        rows.append(dict(output_position=pos+1,
                         control_top5=[[i,x[i]] for i in top],
                         candidate_top5=[[i,y[i]] for i in new],
                         control_top1_margin=x[top[0]]-x[top[1]],
                         candidate_top1_margin=y[new[0]]-y[new[1]],
                         candidate_choice_control_gap=x[top[0]]-x[new[0]],
                         relative_l2=math.sqrt(sum(v*v for v in delta)/norm),
                         mean_absolute_error=sum(abs(v) for v in delta)/domain,
                         max_absolute_error=max(abs(v) for v in delta),
                         kl_control_candidate=kl,
                         exact_fraction=sum(u==v for u,v in zip(x,y,strict=True))/domain))
    return dict(vocab=vocab, domain=domain,
                raw_sha256={"control":sha(control),"candidate":sha(candidate)},
                rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--vocab", type=int, required=True)
    parser.add_argument("--domain", type=int)
    args = parser.parse_args()
    print(json.dumps(compare(args.control, args.candidate, args.vocab,
                             args.vocab if args.domain is None else args.domain), indent=2))


if __name__ == "__main__":
    main()
