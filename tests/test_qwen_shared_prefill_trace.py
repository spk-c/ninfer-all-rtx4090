from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "bench"))
from analyze_qwen_shared_prefill_trace import analyze


def pass_rows(pid, inputs, mixer, layer):
    return [dict(pass_id=pid, layer=0, stage=stage, columns=len(values),
                 column_bytes=8, hashes=values) | {"pass": pid}
            for stage, values in (("input", inputs), ("mixer", mixer), ("layer", layer))]


def fixture():
    # Packed request order differs from submission order. Only input identity
    # determines the mapping, not the equal widths or pass position.
    return (pass_rows(0, ["a", "b"], ["1", "2"], ["3", "4"]) +
            pass_rows(1, ["c", "d"], ["5", "6"], ["7", "8"]) +
            pass_rows(2, ["c", "d", "a", "b"], ["5", "6", "1", "9"], ["7", "8", "3", "a"]))


def test_align_by_content_and_find_first_differing_mixer():
    report = analyze(fixture(), [2, 2])
    assert report["layers"] == 1
    assert report["lanes"][0]["standalone_pass"] == 1
    assert report["lanes"][0]["first_difference"] is None
    assert report["lanes"][1]["standalone_pass"] == 0
    assert report["lanes"][1]["packed_offset"] == 2
    assert report["lanes"][1]["first_difference"] == {
        "layer": 0, "stage": "mixer", "different_columns": 1}


def test_reject_incomplete_packed_trace():
    with pytest.raises(ValueError, match="coverage|complete"):
        analyze(fixture()[:-1], [2, 2])


def test_reject_ambiguous_standalone_identity():
    rows = fixture()
    duplicate = pass_rows(3, ["a", "b"], ["1", "2"], ["3", "4"])
    for row in rows:
        if row["pass"] == 2:
            row["pass"] = 4
    with pytest.raises(ValueError, match="unique input-aligned"):
        analyze(rows + duplicate, [2, 2])


def test_reject_unmatched_inputs():
    rows = fixture()
    rows[6]["hashes"][0] = "e"
    with pytest.raises(ValueError, match="unique input-aligned"):
        analyze(rows, [2, 2])


def test_reject_duplicate_stage():
    with pytest.raises(ValueError, match="duplicate"):
        analyze(fixture() + [fixture()[0]], [2, 2])


def test_gdn_trace_allows_different_tensor_row_sizes():
    from analyze_qwen_shared_prefill_trace import GDN_STAGES

    rows = []
    for pid, values in ((0, ["a", "b"]), (1, ["c", "d"]), (2, ["a", "b", "c", "d"])):
        for i, stage in enumerate(GDN_STAGES):
            hashes = values[:]
            if pid == 2 and stage == "control-beta":
                hashes[2] = "e"
            rows.append({"pass": pid, "layer": 0, "stage": stage,
                         "columns": len(values), "column_bytes": 4 * (i + 1), "hashes": hashes})
    report = analyze(rows, [2, 2], gdn=True)
    assert report["lanes"][0]["first_difference"] is None
    assert report["lanes"][1]["first_difference"]["stage"] == "control-beta"


def test_first_full_attention_trace():
    from analyze_qwen_shared_prefill_trace import ATTENTION_STAGES
    rows = []
    for pid, values in ((0, ["a", "b"]), (1, ["c", "d"]), (2, ["a", "b", "c", "d"])):
        for i, stage in enumerate(ATTENTION_STAGES):
            hashes = values[:]
            if pid == 2 and stage == "query":
                hashes[2] = "e"
            rows.append({"pass": pid, "layer": 3, "stage": stage,
                         "columns": len(values), "column_bytes": 4 * (i + 1), "hashes": hashes})
    report = analyze(rows, [2, 2], attention=True)
    assert report["layers"] == 1
    assert report["lanes"][0]["first_difference"] is None
    assert report["lanes"][1]["first_difference"] == {
        "layer": 3, "stage": "query", "different_columns": 1}
    with pytest.raises(ValueError, match="coverage"):
        analyze(rows[:-1], [2, 2], attention=True)
    with pytest.raises(ValueError, match="choose one"):
        analyze(rows, [2, 2], gdn=True, attention=True)
