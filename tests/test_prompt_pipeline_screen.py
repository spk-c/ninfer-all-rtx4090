from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/bench"))
from prepare_prompt_pipeline_screen import generate_kernel, generate_probe, replace_once


def test_candidate_preserves_kernel_except_shape_and_name():
    source = (ROOT / "src/ops/softmax_attention/dense/causal_cache/int8/prompt_fast.cuh").read_text(encoding="utf-8")
    result = generate_kernel(source)
    begin = "template <typename Geometry, typename Metadata, int Warps, bool PackedValues = false,"
    end = "} // namespace ninfer::ops"
    body = result[result.index(begin):result.index(end)]
    reconstructed = body.replace("screen_prompt_pipeline_kernel(", "causal_attention_prompt_i8_fast_kernel(", 1).replace(
        "using Shape                 = ScreenSingleStageShape<Warps, PackedValues, TuringShapes>;",
        "using Shape                 = CausalPromptI8FastShape<Warps, PackedValues, TuringShapes>;", 1)
    assert reconstructed.rstrip() == source[source.index(begin):source.index(end)].rstrip()
    assert "static constexpr int Stages = 1;" in result


def test_probe_uses_candidate_grid_and_occupancy():
    source = (ROOT / "tools/bench/prompt_nibble_screen.cu").read_text(encoding="utf-8")
    result = generate_probe(source)
    assert "candidate<<<trial_grid,TrialShape::Threads,TrialShape::SmemBytes>>>" in result
    assert "control<<<grid,Shape::Threads,Shape::SmemBytes>>>" in result
    assert result.count("cudaOccupancyMaxActiveBlocksPerMultiprocessor") == 2
    assert "check_output<<<" in result
    assert "screen_i4_fragments" not in result
    assert "run<4>(4096,context,false)" in result
    assert "run<8>(4096,context,false)" in result


@pytest.mark.parametrize("source", ["missing", "x x"])
def test_source_drift_refused(source):
    with pytest.raises(ValueError):
        replace_once(source, "x", "y")
