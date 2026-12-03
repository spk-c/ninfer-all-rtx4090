from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from shared_prefill_matrix import WIDTHS, analyze, matrix


def fixture():
    lines = []
    for widths in WIDTHS:
        lines.append("shared-prefill widths " + " ".join(map(str, widths)) + f" sum {sum(widths)}")
        for i, w in enumerate(widths):
            lines.append(f"shared-prefill-widths: read {i} token 248046 reused 384, computed {w}, largest log probability change 0")
    return "\n".join(lines + ["hybrid prefix real tests passed"])


def test_matrix_complete_and_counterordered():
    arms = list(matrix())
    assert len(set(arms)) == 8
    for i in range(0, 8, 2):
        assert arms[i][:2] == arms[i+1][:2]
        assert arms[i][2] != arms[i+1][2]


def test_readout_gate_and_native_status_are_distinct():
    log = fixture()
    result = analyze(log, 0)
    assert result["native_pass"]
    assert result["readout_pass_cases"] == 8
    assert sum(c["eligible_shape"] for c in result["cases"]) == 6
    assert not analyze(log, 1)["native_pass"]
    assert analyze(log.replace("change 0", "change 0.27", 1), 1)["readout_pass_cases"] == 7


@pytest.mark.parametrize("old,new", [
    ("change 0", "change nan"),
    ("change 0", "change -1"),
    ("read 0 token", "read 2 token"),
    ("widths 22 42 sum 64", "widths 22 42 sum 65"),
])
def test_bad_trace_rejected(old, new):
    with pytest.raises(ValueError):
        analyze(fixture().replace(old, new, 1), 0)


def test_missing_case_rejected():
    with pytest.raises(ValueError):
        analyze(fixture().split("shared-prefill widths 64 64 64 64")[0], 1)


def test_targeted_width65_boundary_reference():
    log = ("shared-prefill widths 9 65 sum 74\n"
           "shared-prefill-widths: read 0 token 248046 reused 384, computed 9, largest log probability change 0\n"
           "shared-prefill-widths: read 1 token 248046 reused 384, computed 65, largest log probability change 0\n"
           "hybrid prefix real tests passed")
    result = analyze(log, 0, ((9, 65),))
    assert result["native_pass"]
    assert result["readout_pass_cases"] == 1
    assert not result["cases"][0]["eligible_shape"]
    with pytest.raises(ValueError):
        analyze(log, 0)
