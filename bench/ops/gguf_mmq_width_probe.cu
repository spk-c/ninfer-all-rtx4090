#include "core/arena.h"
#include "core/device_buffer.h"
#include "core/qtype.h"
#include "core/tensor.h"
#include "core/weight.h"
#include "ops/common/device_route.h"
#include "ops/linear/gguf/ggml_bridge.h"
#include "ops/linear/gguf/ggml_bridge_mmq.cuh"
#include "ops/linear/gguf/gguf_linear.h"

#include <cuda_bf16.h>
#include <cuda_fp16.h>
#include <cuda_runtime.h>

#include <algorithm>
#include <cmath>
#include <climits>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <map>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

using namespace ninfer;
namespace gguf = ninfer::ops::gguf;
namespace detail = ninfer::ops::detail;

struct TypeCase {
    QType qtype;
    gguf::GgmlType type;
    const char* name;
    std::vector<int> half_fields;
};

const TypeCase kCases[] = {
    {QType::GGUF_Q8_0, gguf::GgmlType::Q8_0, "q8_0", {0}},
    {QType::GGUF_Q2_K, gguf::GgmlType::Q2_K, "q2_k", {80, 82}},
    {QType::GGUF_Q3_K, gguf::GgmlType::Q3_K, "q3_k", {108}},
    {QType::GGUF_Q4_K, gguf::GgmlType::Q4_K, "q4_k", {0, 2}},
    {QType::GGUF_Q5_K, gguf::GgmlType::Q5_K, "q5_k", {0, 2}},
    {QType::GGUF_Q6_K, gguf::GgmlType::Q6_K, "q6_k", {208}},
    {QType::GGUF_IQ2_XXS, gguf::GgmlType::IQ2_XXS, "iq2_xxs", {0}},
    {QType::GGUF_IQ2_XS, gguf::GgmlType::IQ2_XS, "iq2_xs", {0}},
    {QType::GGUF_IQ2_S, gguf::GgmlType::IQ2_S, "iq2_s", {0}},
    {QType::GGUF_IQ3_XXS, gguf::GgmlType::IQ3_XXS, "iq3_xxs", {0}},
    {QType::GGUF_IQ3_S, gguf::GgmlType::IQ3_S, "iq3_s", {0}},
    {QType::GGUF_IQ1_S, gguf::GgmlType::IQ1_S, "iq1_s", {0}},
    {QType::GGUF_IQ4_NL, gguf::GgmlType::IQ4_NL, "iq4_nl", {0}},
    {QType::GGUF_IQ4_XS, gguf::GgmlType::IQ4_XS, "iq4_xs", {0}},
    {QType::GGUF_Q4_0, gguf::GgmlType::Q4_0, "q4_0", {0}},
    {QType::GGUF_Q5_0, gguf::GgmlType::Q5_0, "q5_0", {0}},
    {QType::GGUF_Q2_0, gguf::GgmlType::Q2_0, "q2_0", {0}},
    {QType::GGUF_PTQ1_0, gguf::GgmlType::PTQ1_0, "ptq1_0", {26}},
};

// IQ1_M has the routed-expert matrix kernel only, so it is not among the dense cases above.
const TypeCase kIq1m = {QType::GGUF_IQ1_M, gguf::GgmlType::IQ1_M, "iq1_m", {}};
// NVFP4 (four UE4M3 scales, then 32 bytes of E2M1 pairs a 64-value block) runs the async
// comparisons only.
const TypeCase kNvfp4 = {QType::GGUF_NVFP4, gguf::GgmlType::NVFP4, "nvfp4", {}};

void check(cudaError_t status, const char* label) {
    if (status != cudaSuccess) {
        throw std::runtime_error(std::string(label) + ": " + cudaGetErrorString(status));
    }
}

std::uint16_t half_bits(float value) {
    const __half converted = __float2half(value);
    std::uint16_t bits = 0;
    std::memcpy(&bits, &converted, sizeof(bits));
    return bits;
}

std::vector<std::uint8_t> make_weight(const TypeCase& c, int rows, int k, std::uint32_t seed) {
    const gguf::BlockShape block = gguf::block_shape(c.type);
    const std::size_t count = std::size_t(rows) * (k / block.elements);
    std::vector<std::uint8_t> bytes(count * block.bytes);
    std::mt19937 rng(seed);
    std::uniform_int_distribution<int> byte(0, 255);
    std::uniform_real_distribution<float> scale(0.002f, 0.02f);
    for (auto& value : bytes) {
        value = static_cast<std::uint8_t>(byte(rng));
    }
    for (std::size_t i = 0; i < count; ++i) {
        std::uint8_t* base = bytes.data() + i * block.bytes;
        for (const int offset : c.half_fields) {
            const std::uint16_t bits = half_bits(scale(rng));
            std::memcpy(base + offset, &bits, sizeof(bits));
        }
        if (c.type == gguf::GgmlType::NVFP4) {
            // Finite UE4M3 scales from 0.125 to 0.234375 (exponent field 4).
            for (int s = 0; s < 4; ++s) {
                base[s] = static_cast<std::uint8_t>(0x20 | (byte(rng) & 0x07));
            }
        }
        if (c.type == gguf::GgmlType::IQ1_M) {
            // The FP16 scale is spread over the top nibbles of the four scale words (bytes 48-55).
            const std::uint16_t bits = half_bits(scale(rng));
            for (int w = 0; w < 4; ++w) {
                std::uint8_t& high = base[48 + 2 * w + 1];
                high = static_cast<std::uint8_t>((high & 0x0f) | (((bits >> (4 * w)) & 0xf) << 4));
            }
        }
    }
    return bytes;
}


void width_case(const TypeCase& c,int rows,int k){
    constexpr int wide=119, narrow=29, offset=31;
    const auto block=gguf::block_shape(c.type);
    const auto rb=std::int64_t(k/block.elements)*block.bytes;
    auto weights=make_weight(c,rows,k,20261201);
    DeviceBuffer w(weights.size());w.copy_from_host(weights.data(),weights.size());
    std::mt19937 rng(401);std::uniform_real_distribution<float> sample(-.25f,.25f);
    std::vector<__nv_bfloat16> input(std::size_t(k)*wide),residual(std::size_t(rows)*wide);
    for(auto& x:input)x=__float2bfloat16(sample(rng));
    for(auto& x:residual)x=__float2bfloat16(sample(rng));
    DeviceBuffer x(input.size()*2);x.copy_from_host(input.data(),x.bytes);
    std::vector<float> fp[2];std::vector<__nv_bfloat16> bf[2];
    for(int a=0;a<2;++a){
        int n=a?narrow:wide, first=a?offset:0;
        DeviceBuffer act(gguf::matrix_activation_bytes(k,n));
        gguf::quantize_matrix_activation(c.type,static_cast<const __nv_bfloat16*>(x.p)+std::size_t(first)*k,k,n,nullptr,act.p,nullptr);
        DeviceBuffer plane(std::size_t(rows)*n*4),partial(std::size_t(rows)*n*4),
            fix(std::max<std::size_t>(gguf::matrix_fixup_bytes(c.type,rows,n),1)),out(std::size_t(rows)*n*2);
        out.copy_from_host(residual.data()+std::size_t(first)*rows,out.bytes);
        gguf::matrix_product(c.type,w.p,rb,rows,k,act.p,n,static_cast<float*>(plane.p),rows,fix.p,nullptr);
        gguf::matrix_product_bf16(c.type,w.p,rb,rows,k,act.p,n,static_cast<__nv_bfloat16*>(out.p),rows,static_cast<float*>(partial.p),fix.p,nullptr,true);
        check(cudaDeviceSynchronize(),"width compare");
        fp[a].resize(std::size_t(rows)*n);bf[a].resize(std::size_t(rows)*n);
        plane.copy_to_host(fp[a].data(),plane.bytes);out.copy_to_host(bf[a].data(),out.bytes);
    }
    double ss=0,ee=0,maxd=0,maxbf=0;
    std::size_t exact=0,bexact=0;
    for(std::size_t i=0;i<fp[1].size();++i){
        auto j=i+std::size_t(offset)*rows;
        double a=fp[0][j],b=fp[1][i],d=a-b;
        double bd=double(__bfloat162float(bf[0][j]))-double(__bfloat162float(bf[1][i]));
        if(!std::isfinite(a)||!std::isfinite(b)||!std::isfinite(bd))throw std::runtime_error("nonfinite");
        ss+=b*b;ee+=d*d;maxd=std::max(maxd,std::abs(d));maxbf=std::max(maxbf,std::abs(bd));
        exact+=a==b;bexact+=std::memcmp(&bf[0][j],&bf[1][i],2)==0;
    }
    std::cout<<c.name<<" rows="<<rows<<" k="<<k<<" elements="<<fp[1].size()<<" exact_fp32="<<exact
        <<" relative_l2="<<std::sqrt(ee/ss)<<" max_abs="<<maxd<<" exact_bf16_accumulate="<<bexact<<" max_bf16_abs="<<maxbf<<std::endl;
}
}
int main(){
    try{
        for(auto& c:kCases){
            if(c.type!=gguf::GgmlType::IQ3_S&&c.type!=gguf::GgmlType::IQ3_XXS&&c.type!=gguf::GgmlType::IQ2_S&&c.type!=gguf::GgmlType::IQ4_XS&&c.type!=gguf::GgmlType::Q4_K)continue;
            width_case(c,17408,5120);width_case(c,5120,17408);
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
}
