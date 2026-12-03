from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools/bench"))
from prepare_prompt_live_range_screen import generate_kernel, generate_probe


def test_generated_variants_keep_original_arithmetic_as_control():
    source=(ROOT/"src/ops/softmax_attention/dense/causal_cache/int8/prompt_fast.cuh").read_text(encoding="utf-8")
    result=generate_kernel(source)
    assert "template <int Variant, typename Geometry" in result
    assert "if constexpr (Variant & 1)" in result
    assert "if constexpr (Variant & 2)" in result
    assert "float acc[AccOuter][AccInner][4];" in result
    assert "using Shape                 = CausalPromptI8FastShape<Warps, PackedValues, TuringShapes>;" in result
    assert "screen_i4_fragments" not in result
    assert result.count("causal_i4_value_quad_fragments(")==2
    assert "s0=__fmaf_rn(qs0*ks0,static_cast<float>(c0),s0);" in result


def test_probe_preserves_comparison_and_uses_same_shape():
    source=(ROOT/"tools/bench/prompt_nibble_screen.cu").read_text(encoding="utf-8")
    result=generate_probe(source)
    assert "using TrialShape=Shape;" in result
    assert "check_output<<<" in result
    assert "screen_prompt_live_range_kernel<Variant,CausalD256H24Kv4,Meta,8,true" in result
    assert "run<1>(4096,context,false)" in result
    assert "run<2>(4096,context,false)" in result
    assert "run<3>(4096,context,false)" in result
    assert "ScreenSingleStageShape" not in result
