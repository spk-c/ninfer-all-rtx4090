from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from compare_qwen_logprobs import compare, read_trace


def write_trace(path, selected, without_logprobs=None):
    plain = without_logprobs if without_logprobs is not None else selected
    content = ["prompt 12", "run 0 0", " ".join(map(str, plain)),
               "run 1 256", " ".join(map(str, selected))]
    content.extend(f"lp {token} -0.5 {token}:-0.5" for token in selected)
    path.write_text("\n".join(content), encoding="utf-8")


def test_greedy_mismatch_reports_aligned_logprobs(tmp_path):
    k0, k7 = tmp_path / "k0.txt", tmp_path / "k7.txt"
    write_trace(k0, [1] * 256)
    write_trace(k7, [1] * 36 + [2] * 220)
    observed = compare(read_trace(k0, 12), read_trace(k7, 12))
    assert observed["first_mismatch"] == 37
    assert observed["control"]["id"] == 1
    assert observed["candidate"]["top"] == {2: -0.5}


def test_logprob_replay_rejects_changed_generation(tmp_path):
    trace = tmp_path / "trace.txt"
    write_trace(trace, [1] * 256, [2] * 256)
    with pytest.raises(ValueError, match="generation changed"):
        read_trace(trace, 12)


def test_raw_special_tokens_are_not_removed_from_logprob_trace(tmp_path):
    trace = tmp_path / "trace.txt"
    tokens = [1] * 100 + [248046, 198, 248045, 846] + [1] * 152
    write_trace(trace, tokens)
    generated, rows = read_trace(trace, 12)
    assert generated == tokens
    assert [row["id"] for row in rows] == tokens

    lines = trace.read_text(encoding="utf-8").splitlines()
    lines[3] = "run 1 255"
    del lines[105]
    trace.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError, match="logprob rows are incomplete"):
        read_trace(trace, 12)


def test_logprob_replay_rejects_misaligned_rows(tmp_path):
    trace = tmp_path / "trace.txt"
    write_trace(trace, [1] * 256)
    lines = trace.read_text(encoding="utf-8").splitlines()
    lines[5] = "lp 2 -0.5 2:-0.5"
    trace.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError, match="not aligned"):
        read_trace(trace, 12)
