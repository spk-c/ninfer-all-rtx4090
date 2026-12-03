"""Generate a local candidate from the exact live NgramProposer header.

No runtime source edit. Same index, hash, ring and tie ordering. Only materialize
the winning continuation, rather than allocate a vector for each eligible match.
"""
import argparse
import hashlib
from pathlib import Path

OLD = """        Match best;
        if (maximum == 0) { return best; }"""
NEW = """        Match best;
        if (maximum == 0) { return best; }
        std::uint64_t best_start = 0;
        std::size_t best_count = 0;"""
OLD_DRAFT = """                std::vector<Token> draft;
                for (std::uint64_t p = entry.end; p < end_ && draft.size() < maximum; ++p) {
                    const auto token = at(p);
                    if (token < 0) { break; }
                    draft.push_back(token);
                }
                if (!draft.empty() &&
                    (matched > best.matched || draft.size() > best.tokens.size())) {
                    best = {std::move(draft), matched};
                }"""
NEW_DRAFT = """                const auto bound = std::min<std::uint64_t>(end_ - entry.end, maximum);
                if (matched == best.matched && bound <= best_count) { continue; }
                std::size_t count = 0;
                for (; count < bound; ++count) {
                    if (at(entry.end + count) < 0) { break; }
                }
                if (count != 0 && (matched > best.matched || count > best_count)) {
                    best_start = entry.end;
                    best_count = count;
                    best.matched = matched;
                }"""
OLD_RETURN = """        return best;
    }

private:
    struct Entry"""
NEW_RETURN = """        best.tokens.reserve(best_count);
        for (std::size_t i = 0; i < best_count; ++i) {
            best.tokens.push_back(at(best_start + i));
        }
        return best;
    }

private:
    struct Entry"""


def generate(source):
    # Reconstruct the old reference after promoting the candidate, so this
    # benchmark remains reproducible without a separate checkout.
    transforms = ((OLD, NEW), (OLD_DRAFT, NEW_DRAFT), (OLD_RETURN, NEW_RETURN))
    old_source = source
    for old, new in transforms:
        if old_source.count(new) == 1:
            old_source = old_source.replace(new, old, 1)
        elif old_source.count(old) != 1:
            raise ValueError("unexpected NgramProposer implementation")
    candidate = old_source
    for old, new in transforms:
        if candidate.count(old) != 1:
            raise ValueError("unexpected reference implementation")
        candidate = candidate.replace(old, new, 1)
    namespace = "namespace ninfer::models::qwen3_5::detail {"
    return (old_source.replace(namespace,
            "namespace ninfer::models::qwen3_5::ngram_screen_control {", 1),
            candidate.replace(namespace,
            "namespace ninfer::models::qwen3_5::ngram_screen_candidate {", 1))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    root = Path(__file__).resolve().parents[2]
    path = root / "src/models/qwen3_5/program/ngram_proposer.h"
    source = path.read_text(encoding="utf-8")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    control, candidate = generate(source)
    control_path = args.out.with_name("ngram_lazy_control.h")
    with control_path.open("x", encoding="utf-8") as f:
        f.write(control)
    with args.out.open("x", encoding="utf-8") as f:
        f.write(candidate)
    print("control_sha256", hashlib.sha256(control_path.read_bytes()).hexdigest())
    print("candidate_sha256", hashlib.sha256(args.out.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
