"""Generate SM89 packed prompt single-stage candidates from the live kernel.

Compare the existing 8-warp two-stage control to 4- and 8-warp single-stage
shapes. Keep arithmetic, key order, and all input/output layouts identical.
Reuse the previously qualified direct-kernel probe's fixtures and timing loop.
"""
import argparse
import hashlib
from pathlib import Path


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"unexpected source: {old[:90]}")
    return text.replace(old, new, 1)


def generate_kernel(source):
    begin = "template <typename Geometry, typename Metadata, int Warps, bool PackedValues = false,"
    end = "} // namespace ninfer::ops"
    if source.count(begin) != 1 or source.count(end) != 1:
        raise ValueError("unexpected kernel source")
    kernel = source[source.index(begin):source.index(end)]
    kernel = replace_once(kernel, "causal_attention_prompt_i8_fast_kernel(",
                          "screen_prompt_pipeline_kernel(")
    kernel = replace_once(kernel,
        "using Shape                 = CausalPromptI8FastShape<Warps, PackedValues, TuringShapes>;",
        "using Shape                 = ScreenSingleStageShape<Warps, PackedValues, TuringShapes>;")
    return ('#pragma once\n#include "ops/softmax_attention/dense/causal_cache/int8/prompt_fast.cuh"\n'
            'namespace ninfer::ops {\n'
            'template<int Warps, bool PackedValues, bool TuringShapes>\n'
            'struct ScreenSingleStageShape : CausalPromptI8FastShape<Warps,PackedValues,TuringShapes> {\n'
            '    using Base = CausalPromptI8FastShape<Warps,PackedValues,TuringShapes>;\n'
            '    static constexpr int Stages = 1;\n'
            '    static constexpr int SmemBytes = Base::QBytes + CausalPromptI8FastStage<PackedValues>::Bytes;\n'
            '};\n'+kernel+'\n} // namespace ninfer::ops\n')


def generate_probe(source):
    source = replace_once(source, '#include "prompt_nibble_candidate.cuh"',
                          '#include "prompt_pipeline_candidate.cuh"')
    start = source.index("__global__ void oracle(")
    stop = source.index("__global__ void init_bytes(")
    source = source[:start]+source[stop:]
    source = replace_once(source, "void run(int width,int context,bool stress) {",
                          "template<int Warps> void run(int width,int context,bool stress) {")
    source = replace_once(source, "using Meta=PagedKVBatchMetadata<false>;",
                          "using TrialShape=ScreenSingleStageShape<Warps,true,false>;\n    using Meta=PagedKVBatchMetadata<false>;")
    source = replace_once(source,
        "screen_prompt_nibble_kernel<CausalD256H24Kv4,Meta,8,true,KvKeyCoding::Int8,false,false>",
        "screen_prompt_pipeline_kernel<CausalD256H24Kv4,Meta,Warps,true,KvKeyCoding::Int8,false,false>")
    source = replace_once(source,
        "CHECK(cudaFuncSetAttribute(candidate,cudaFuncAttributeMaxDynamicSharedMemorySize,Shape::SmemBytes));",
        """CHECK(cudaFuncSetAttribute(candidate,cudaFuncAttributeMaxDynamicSharedMemorySize,TrialShape::SmemBytes));
    cudaFuncAttributes ac{},bc{};
    int ca=0,cb=0;
    CHECK(cudaFuncGetAttributes(&ac,control));
    CHECK(cudaFuncGetAttributes(&bc,candidate));
    CHECK(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&ca,control,Shape::Threads,Shape::SmemBytes));
    CHECK(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&cb,candidate,TrialShape::Threads,TrialShape::SmemBytes));
    if(width==129 && !stress)
        std::cout<<"resources,"<<Warps<<','<<ac.numRegs<<','<<bc.numRegs<<','
                 <<Shape::SmemBytes<<','<<TrialShape::SmemBytes<<','<<ca<<','<<cb<<','
                 <<ac.localSizeBytes<<','<<bc.localSizeBytes<<std::endl;""")
    source = replace_once(source, "const dim3 grid((width+Shape::Br-1)/Shape::Br,H);",
        "const dim3 grid((width+Shape::Br-1)/Shape::Br,H);\n    const dim3 trial_grid((width+TrialShape::Br-1)/TrialShape::Br,H);")
    source = replace_once(source, "candidate<<<grid,Shape::Threads,Shape::SmemBytes>>>",
        "candidate<<<trial_grid,TrialShape::Threads,TrialShape::SmemBytes>>>")
    for label in ("parity","sample","summary"):
        source = replace_once(source, f'<<"{label},"<<width', f'<<"{label},"<<Warps<<\',\'<<width')
    start = source.index("        Buffer<unsigned> errors(1);",source.index("int main()"))
    stop = source.index("        return 0;",start)
    source = source[:start]+"""        run<4>(129,65,false);run<8>(129,65,false);
        run<4>(129,65,true);run<8>(129,65,true);
        run<4>(257,1023,true);run<8>(257,1023,true);
        for(int context:{0,28672,126976,192512}) {
            if(context%2==0 && context/4096%2==0) {
                run<4>(4096,context,false);run<8>(4096,context,false);
            } else {
                run<8>(4096,context,false);run<4>(4096,context,false);
            }
        }
"""+source[stop:]
    return source


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[2]
    source=root/"src/ops/softmax_attention/dense/causal_cache/int8/prompt_fast.cuh"
    probe=root/"tools/bench/prompt_nibble_screen.cu"
    a.out.mkdir(parents=True,exist_ok=False)
    for name,body in (
        ("prompt_pipeline_candidate.cuh",generate_kernel(source.read_text(encoding="utf-8"))),
        ("prompt_pipeline_screen.cu",generate_probe(probe.read_text(encoding="utf-8")))):
        path=a.out/name
        path.write_text(body,encoding="utf-8")
        print(name,hashlib.sha256(path.read_bytes()).hexdigest())
    print("original_kernel_sha256",hashlib.sha256(source.read_bytes()).hexdigest())
    print("fixture_sha256",hashlib.sha256(probe.read_bytes()).hexdigest())


if __name__=="__main__":
    main()
