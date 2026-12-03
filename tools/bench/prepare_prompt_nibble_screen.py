"""Generate a focused candidate from the exact current INT8 prompt kernel.

The signed nibble expansion is the only changed arithmetic. For high nibbles
the biased mantissa is 1024 + 16*b; multiplying by 1/16 and subtracting 72
gives b-8 exactly. The represented scale multiply remains separate.
"""
import argparse
import hashlib
from pathlib import Path

HELPER = r"""
__device__ __forceinline__ void screen_i4_fragments(unsigned codes, unsigned scales,
                                                   unsigned (&out)[4]) {
    const unsigned biased = codes ^ 0x88888888u;
    const __half2 offset = __float2half2_rn(1032.0f);
    const __half2 factor = __float2half2_rn(0.0625f);
    const __half2 addend = __float2half2_rn(-72.0f);
    const __half2 s2 = load_vec<__half2>(&scales);
#pragma unroll
    for (int p = 0; p < 2; ++p) {
        const unsigned pair = biased >> (8*p);
        const unsigned low = (pair & 0x000F000Fu) | 0x64006400u;
        const unsigned high = (pair & 0x00F000F0u) | 0x64006400u;
        const __half2 even = __hsub2(load_vec<__half2>(&low), offset);
        const __half2 odd = __hfma2(load_vec<__half2>(&high), factor, addend);
        out[2*p] = load_vec<unsigned>(&(__half2 const&)(__hmul2(even,s2)));
        out[2*p+1] = load_vec<unsigned>(&(__half2 const&)(__hmul2(odd,s2)));
    }
}
""".replace("out[2*p] = load_vec<unsigned>(&(__half2 const&)(__hmul2(even,s2)));",
           "const __half2 lo = __hmul2(even,s2);\n        out[2*p] = load_vec<unsigned>(&lo);").replace(
           "out[2*p+1] = load_vec<unsigned>(&(__half2 const&)(__hmul2(odd,s2)));",
           "const __half2 hi = __hmul2(odd,s2);\n        out[2*p+1] = load_vec<unsigned>(&hi);")


def generate(source):
    begin = "template <typename Geometry, typename Metadata, int Warps, bool PackedValues = false,"
    end = "} // namespace ninfer::ops"
    if source.count(begin)!=1 or source.count(end)!=1:
        raise ValueError("unexpected kernel source")
    kernel=source[source.index(begin):source.index(end)]
    if kernel.count("causal_i4_value_quad_fragments(")!=2:
        raise ValueError("unexpected packed PV decode call sites")
    return ("#pragma once\n#include \"ops/softmax_attention/dense/causal_cache/int8/prompt_fast.cuh\"\n"
            "namespace ninfer::ops {\n"+HELPER+
            kernel.replace("causal_attention_prompt_i8_fast_kernel(", "screen_prompt_nibble_kernel(",1)
                  .replace("causal_i4_value_quad_fragments(", "screen_i4_fragments(")+
            "\n} // namespace ninfer::ops\n")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    src=Path(__file__).resolve().parents[2]/"src/ops/softmax_attention/dense/causal_cache/int8/prompt_fast.cuh"
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("x",encoding="utf-8") as f:
        f.write(generate(src.read_text(encoding="utf-8")))
    print("original_sha256",hashlib.sha256(src.read_bytes()).hexdigest())
    print("candidate_sha256",hashlib.sha256(a.out.read_bytes()).hexdigest())

if __name__=="__main__":
    main()
