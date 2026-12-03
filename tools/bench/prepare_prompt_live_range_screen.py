"""Isolate register live-range changes in the SM89 packed prompt kernel.

Variants preserve each score's G64 FMA order and each PV fragment's key-tile
accumulation order. They do not narrow the persistent FP32 output accumulator.
"""
import argparse
import hashlib
from pathlib import Path
from prepare_prompt_pipeline_screen import replace_once, generate_probe as pipeline_probe

QK = r"""        if constexpr (Variant & 1) {
#pragma unroll
            for (int nt = 0; nt < QKNt; ++nt) {
                float s0=0.0f, s1=0.0f, s2=0.0f, s3=0.0f;
#pragma unroll
                for (int grp = 0; grp < Groups; ++grp) {
                    int c0=0,c1=0,c2=0,c3=0;
#pragma unroll
                    for (int kk = 0; kk < GroupKc; ++kk) {
                        unsigned af[4],bf[2];
                        const int acol=(grp*GroupKc+kk)*16+a_coloff;
                        ldmatrix_x4(af[0],af[1],af[2],af[3],
                            smem_addr(&q_b16[(row_base+a_rowoff)*DB16+
                                causal_prompt_swz(row_base+a_rowoff,acol)]));
                        const int brow=nt*8+a_rin;
                        const int bcol=(grp*GroupKc+kk)*16+b_koff;
                        ldmatrix_x2(bf[0],bf[1],
                            smem_addr(&k_b16[brow*DB16+causal_prompt_swz(brow,bcol)]));
                        mma_s8(c0,c1,c2,c3,af[0],af[1],af[2],af[3],bf[0],bf[1]);
                    }
                    const int keya=nt*8+2*lid;
                    const float ks0=__half2float(ks_s[keya*Groups+grp]);
                    const float ks1=__half2float(ks_s[(keya+1)*Groups+grp]);
                    const float qs0=q_scale_r[0][grp],qs1=q_scale_r[1][grp];
                    s0=__fmaf_rn(qs0*ks0,static_cast<float>(c0),s0);
                    s1=__fmaf_rn(qs0*ks1,static_cast<float>(c1),s1);
                    s2=__fmaf_rn(qs1*ks0,static_cast<float>(c2),s2);
                    s3=__fmaf_rn(qs1*ks1,static_cast<float>(c3),s3);
                }
                score[nt][0]=s0;score[nt][1]=s1;score[nt][2]=s2;score[nt][3]=s3;
            }
        } else {
"""
PV = r"""                if constexpr (Variant & 2) {
                    const unsigned x0=r0^0x88888888u,x1=r1^0x88888888u;
                    const __half2 offset=__float2half2_rn(1032.0f);
#pragma unroll
                    for(int r=0;r<4;++r) {
                        const unsigned l=((x0>>(4*r))&0x000F000Fu)|0x64006400u;
                        const unsigned hbits=((x1>>(4*r))&0x000F000Fu)|0x64006400u;
                        const __half2 dl=__hmul2(__hsub2(load_vec<__half2>(&l),offset),lo);
                        const __half2 dh=__hmul2(__hsub2(load_vec<__half2>(&hbits),offset),hi);
                        causal_prompt_i8_fast_mma_f16_acc(h[r][0],h[r][1],pa[j][0],pa[j][1],
                            pa[j][2],pa[j][3],load_vec<unsigned>(&dl),load_vec<unsigned>(&dh));
                    }
                } else {
"""


def generate_kernel(source):
    begin="template <typename Geometry, typename Metadata, int Warps, bool PackedValues = false,"
    end="} // namespace ninfer::ops"
    if source.count(begin)!=1 or source.count(end)!=1:
        raise ValueError("unexpected kernel source")
    kernel=source[source.index(begin):source.index(end)]
    kernel=replace_once(kernel,begin,begin.replace("template <", "template <int Variant, "))
    kernel=replace_once(kernel,"causal_attention_prompt_i8_fast_kernel(","screen_prompt_live_range_kernel(")
    start=kernel.index("#pragma unroll\n        for (int grp = 0; grp < Groups; ++grp) {",
                       kernel.index("float score[QKNt][4];"))
    stop=kernel.index("        const bool full_tile",start)
    kernel=kernel[:start]+QK+kernel[start:stop]+"        }\n\n"+kernel[stop:]
    start=kernel.index("                unsigned b_lo[4], b_hi[4];",kernel.index("const auto pv_packed"))
    stop=kernel.index("            }\n#pragma unroll\n            for (int r = 0; r < 4; ++r)",start)
    kernel=kernel[:start]+PV+kernel[start:stop]+"                }\n"+kernel[stop:]
    return ('#pragma once\n#include "ops/softmax_attention/dense/causal_cache/int8/prompt_fast.cuh"\n'
            'namespace ninfer::ops {\n'+kernel+'\n} // namespace ninfer::ops\n')


def generate_probe(source):
    probe=pipeline_probe(source)
    probe=replace_once(probe,'#include "prompt_pipeline_candidate.cuh"','#include "prompt_live_range_candidate.cuh"')
    probe=replace_once(probe,"template<int Warps> void run","template<int Variant> void run")
    probe=replace_once(probe,"using TrialShape=ScreenSingleStageShape<Warps,true,false>;","using TrialShape=Shape;")
    probe=replace_once(probe,"screen_prompt_pipeline_kernel<CausalD256H24Kv4,Meta,Warps,true,KvKeyCoding::Int8,false,false>",
        "screen_prompt_live_range_kernel<Variant,CausalD256H24Kv4,Meta,8,true,KvKeyCoding::Int8,false,false>")
    probe=probe.replace("<<Warps<<", "<<Variant<<")
    start=probe.index("        run<4>(129")
    stop=probe.index("        return 0;",start)
    probe=probe[:start]+"""        run<1>(129,65,false);run<2>(129,65,false);run<3>(129,65,false);
        run<1>(129,65,true);run<2>(129,65,true);run<3>(129,65,true);
        run<1>(257,1023,true);run<2>(257,1023,true);run<3>(257,1023,true);
        for(int context:{0,28672,126976,192512}) {
            if(context/4096%2==0) {
                run<1>(4096,context,false);run<2>(4096,context,false);run<3>(4096,context,false);
            } else {
                run<3>(4096,context,false);run<2>(4096,context,false);run<1>(4096,context,false);
            }
        }
"""+probe[stop:]
    return probe


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[2]
    source=root/"src/ops/softmax_attention/dense/causal_cache/int8/prompt_fast.cuh"
    fixture=root/"tools/bench/prompt_nibble_screen.cu"
    a.out.mkdir(parents=True,exist_ok=False)
    for name,body in (
        ("prompt_live_range_candidate.cuh",generate_kernel(source.read_text(encoding="utf-8"))),
        ("prompt_live_range_screen.cu",generate_probe(fixture.read_text(encoding="utf-8")))):
        path=a.out/name
        path.write_text(body,encoding="utf-8")
        print(name,hashlib.sha256(path.read_bytes()).hexdigest())
    print("original_kernel_sha256",hashlib.sha256(source.read_bytes()).hexdigest())
    print("fixture_sha256",hashlib.sha256(fixture.read_bytes()).hexdigest())


if __name__=="__main__":
    main()
