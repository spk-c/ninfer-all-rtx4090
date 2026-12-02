// Standalone native SM89 screen. The build driver generates an isolated header
// overlay with only the K-group unroll count parameterized. Production routes
// and weights are not edited. Synthetic finite data; not a model benchmark.
#include "q8_ksplit_unroll_probe.cuh"
#include "ops/linear_swiglu/q8/q8_linear_swiglu_output.cuh"
#include <cuda_fp16.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <stdexcept>
#include <vector>

using namespace ninfer::ops::detail;
static void check(cudaError_t result) {
    if (result != cudaSuccess) throw std::runtime_error(cudaGetErrorString(result));
}
template<class T> struct Buffer {
    T* p = nullptr;
    explicit Buffer(std::size_t n) { check(cudaMalloc(&p, n * sizeof(T))); }
    ~Buffer() { cudaFree(p); }
    Buffer(const Buffer&) = delete;
};
__host__ __device__ unsigned mix(unsigned n) {
    n ^= n >> 16; n *= 0x7feb352dU; n ^= n >> 15;
    n *= 0x846ca68bU; return n ^ (n >> 16);
}
__global__ void fill_codes(std::uint8_t* p, std::size_t n) {
    for (std::size_t i = blockIdx.x * blockDim.x + threadIdx.x; i < n; i += gridDim.x * blockDim.x)
        p[i] = static_cast<std::uint8_t>(mix(static_cast<unsigned>(i)) % 255 - 127);
}
__global__ void fill_scales(__half* p, std::size_t n) {
    for (std::size_t i = blockIdx.x * blockDim.x + threadIdx.x; i < n; i += gridDim.x * blockDim.x)
        p[i] = __float2half_rn(0.00005f + 0.0004f * (mix(static_cast<unsigned>(i) + 71) % 1024) / 1024);
}
__global__ void fill_input(__nv_bfloat16* p, std::size_t n) {
    for (std::size_t i = blockIdx.x * blockDim.x + threadIdx.x; i < n; i += gridDim.x * blockDim.x)
        p[i] = __float2bfloat16_rn((static_cast<int>(mix(static_cast<unsigned>(i) + 101) % 2048) - 1024) / 2048.f);
}
template<class Base, int U> struct UnrollSchedule : Base {
    static constexpr int kProbeUnroll = U;
};
template<int U, int Blocks>
void gateup(const __nv_bfloat16* x, const std::uint8_t* codes, const __half* scales,
            __nv_bfloat16* out, int columns) {
    using G = Q8LinearGeometry<34816, 5120>;
    using S = UnrollSchedule<Q8KSplitSchedule<4, 8, Blocks, Q8KSplitScaleAccess::Shared>, U>;
    using R = Q8SwiGluPairedRows<17408>;
    const Q8ContiguousOutput output{out, 17408};
    q8_ksplit_mma_kernel<G, 8, S, Q8ContiguousOutput, Q8SwiGluDirectEpilogue, R, true, true>
        <<<17408 / R::kOutputRowsPerCta, S::kThreads>>>(
            x, codes, reinterpret_cast<const std::uint8_t*>(scales), output,
            Q8SwiGluDirectEpilogue{out, 17408}, R{}, columns);
    check(cudaGetLastError());
}
template<int U, int Blocks>
cudaFuncAttributes gate_attributes() {
    using G = Q8LinearGeometry<34816, 5120>;
    using S = UnrollSchedule<Q8KSplitSchedule<4, 8, Blocks, Q8KSplitScaleAccess::Shared>, U>;
    cudaFuncAttributes a{};
    check(cudaFuncGetAttributes(&a, q8_ksplit_mma_kernel<G, 8, S, Q8ContiguousOutput,
          Q8SwiGluDirectEpilogue, Q8SwiGluPairedRows<17408>, true, true>));
    return a;
}
using Launch = void(*)(const __nv_bfloat16*, const std::uint8_t*, const __half*, __nv_bfloat16*, int);
struct Variant { const char* name; Launch launch; cudaFuncAttributes attr; };
int main() try {
    constexpr int k = 5120, rows = 34816, m = rows / 2, cap = 8;
    Buffer<std::uint8_t> codes(std::size_t(rows) * k);
    Buffer<__half> scales(std::size_t(rows) * k / 32);
    Buffer<__nv_bfloat16> input(k * cap), output(m * cap);
    fill_codes<<<1024,256>>>(codes.p, std::size_t(rows) * k);
    fill_scales<<<1024,256>>>(scales.p, std::size_t(rows) * k / 32);
    fill_input<<<32,256>>>(input.p, k * cap);
    check(cudaDeviceSynchronize());
    const std::array variants{
        Variant{"base", gateup<0,2>, gate_attributes<0,2>()},
        Variant{"u4", gateup<4,2>, gate_attributes<4,2>()},
        Variant{"u4_b4", gateup<4,4>, gate_attributes<4,4>()},
        Variant{"base_b4", gateup<0,4>, gate_attributes<0,4>()},
        Variant{"u1", gateup<1,2>, gate_attributes<1,2>()},
    };
    cudaEvent_t start, stop;
    check(cudaEventCreate(&start)); check(cudaEventCreate(&stop));
    bool valid = true;
    for (int cols : {3, 5, 7, 8}) {
        std::vector<std::uint16_t> ref(m * cols), actual(m * cols);
        variants[0].launch(input.p,codes.p,scales.p,output.p,cols);
        check(cudaMemcpy(ref.data(),output.p,ref.size()*2,cudaMemcpyDeviceToHost));
        std::array<std::vector<float>, variants.size()> samples;
        for (auto v : variants)
            for(int i=0;i<4;++i) v.launch(input.p,codes.p,scales.p,output.p,cols);
        check(cudaDeviceSynchronize());
        for (int rep=0;rep<15;++rep) {
            for (std::size_t j=0;j<variants.size();++j) {
                const auto i = (rep % 2 ? variants.size()-1-j : j);
                check(cudaEventRecord(start));
                for (int n=0;n<10;++n)
                    variants[i].launch(input.p,codes.p,scales.p,output.p,cols);
                check(cudaEventRecord(stop)); check(cudaEventSynchronize(stop));
                float ms=0; check(cudaEventElapsedTime(&ms,start,stop));
                samples[i].push_back(ms/10);
            }
        }
        for (std::size_t i=0;i<variants.size();++i) {
            const auto v=variants[i];
            v.launch(input.p,codes.p,scales.p,output.p,cols);
            check(cudaMemcpy(actual.data(),output.p,actual.size()*2,cudaMemcpyDeviceToHost));
            std::size_t exact=0;
            bool finite=true;
            for (std::size_t j=0;j<ref.size();++j) {
                exact += ref[j]==actual[j];
                finite &= (actual[j] & 0x7f80U) != 0x7f80U;
            }
            valid &= exact==ref.size() && finite;
            auto& s=samples[i]; std::sort(s.begin(),s.end());
            std::printf("cols=%d variant=%s regs=%d local=%zu shared=%zu exact=%zu total=%zu finite=%d median_ms=%.8f min_ms=%.8f max_ms=%.8f\n",
                        cols,v.name,v.attr.numRegs,v.attr.localSizeBytes,v.attr.sharedSizeBytes,
                        exact,ref.size(),finite,s[s.size()/2],s.front(),s.back());
        }
    }
    check(cudaEventDestroy(start)); check(cudaEventDestroy(stop));
    return valid ? 0 : 1;
} catch(const std::exception& e) {
    std::fprintf(stderr,"%s\n",e.what()); return 2;
}
