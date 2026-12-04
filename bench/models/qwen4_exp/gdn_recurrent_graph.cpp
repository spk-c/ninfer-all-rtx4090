// A/B probe of the recurrent GDN path with fixed inputs and state, no model.
#include "core/device_buffer.h"
#include "core/device_launch.h"
#include "ops/linear_attention/gated_delta_net/launch.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <random>
#include <vector>
using namespace ninfer;

int main() {
    int devices = 0;
    if (cudaGetDeviceCount(&devices) != cudaSuccess || !devices) return 77;
    std::mt19937 rng(42);
    constexpr int d = 128, hq = 16, hv = 32, calls = 32;
    for (auto type : {DType::FP32, DType::FP16}) {
        for (int tokens : {1, 4, 8, 16}) {
            std::vector<std::uint16_t> q(d*hq*tokens), k(q.size()), v(d*hv*tokens);
            for (auto* values : {&q,&k,&v}) for (auto& x : *values) x = 0x3c00 + rng()%128;
            std::vector<float> gates(hv*tokens, -0.5f), beta(hv*tokens, 0.4f);
            const auto state_bytes = d*d*hv*(type == DType::FP32 ? 4 : 2);
            DeviceBuffer dq(q.size()*2), dk(k.size()*2), dv(v.size()*2),
                dg(gates.size()*4), db(beta.size()*4), ds(state_bytes), dsout(state_bytes),
                dout(v.size()*2);
            CUDA_CHECK(cudaMemcpy(dq.p,q.data(),q.size()*2,cudaMemcpyHostToDevice));
            CUDA_CHECK(cudaMemcpy(dk.p,k.data(),k.size()*2,cudaMemcpyHostToDevice));
            CUDA_CHECK(cudaMemcpy(dv.p,v.data(),v.size()*2,cudaMemcpyHostToDevice));
            CUDA_CHECK(cudaMemcpy(dg.p,gates.data(),gates.size()*4,cudaMemcpyHostToDevice));
            CUDA_CHECK(cudaMemcpy(db.p,beta.data(),beta.size()*4,cudaMemcpyHostToDevice));
            CUDA_CHECK(cudaMemset(ds.p,0,state_bytes));
            Tensor qt(dq.p,DType::BF16,{d,hq,tokens}), kt(dk.p,DType::BF16,{d,hq,tokens}),
                vt(dv.p,DType::BF16,{d,hv,tokens}), gt(dg.p,DType::FP32,{hv,tokens}),
                bt(db.p,DType::FP32,{hv,tokens}), st(ds.p,type,{d,d,hv}),
                next(dsout.p,type,{d,d,hv}), out(dout.p,DType::BF16,{d,hv,tokens});
            cudaStream_t stream{};
            cudaEvent_t start{},stop{};
            CUDA_CHECK(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
            CUDA_CHECK(cudaEventCreate(&start));
            CUDA_CHECK(cudaEventCreate(&stop));
            const auto run = [&] {
                ops::detail::gated_delta_net::launch_recurrent_inout(qt,kt,vt,gt,bt,
                    1.0f/std::sqrt(float(d)),true,st,next,out,stream);
            };
            run();
            CUDA_CHECK(cudaStreamSynchronize(stream));
            cudaGraph_t graph{};
            cudaGraphExec_t exec{};
            CUDA_CHECK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
            for (int i=0;i<calls;++i) run();
            CUDA_CHECK(cudaStreamEndCapture(stream,&graph));
            CUDA_CHECK(cudaGraphInstantiate(&exec,graph,0));
            for (int i=0;i<10;++i) CUDA_CHECK(cudaGraphLaunch(exec,stream));
            CUDA_CHECK(cudaStreamSynchronize(stream));
            std::vector<float> results;
            for (int i=0;i<33;++i) {
                CUDA_CHECK(cudaEventRecord(start,stream));
                CUDA_CHECK(cudaGraphLaunch(exec,stream));
                CUDA_CHECK(cudaEventRecord(stop,stream));
                CUDA_CHECK(cudaEventSynchronize(stop));
                float ms=0;
                CUDA_CHECK(cudaEventElapsedTime(&ms,start,stop));
                results.push_back(ms*1000/calls);
            }
            std::sort(results.begin(),results.end());
            std::vector<unsigned char> data(state_bytes+v.size()*2);
            CUDA_CHECK(cudaMemcpy(data.data(),dsout.p,state_bytes,cudaMemcpyDeviceToHost));
            CUDA_CHECK(cudaMemcpy(data.data()+state_bytes,dout.p,v.size()*2,cudaMemcpyDeviceToHost));
            std::uint64_t hash=1469598103934665603ull;
            for (auto x : data) hash=(hash^x)*1099511628211ull;
            std::printf("state=%d tokens=%d median_us=%.3f p95_us=%.3f hash=%llu\n",
                        type==DType::FP32?32:16,tokens,results[16],results[31],
                        static_cast<unsigned long long>(hash));
            CUDA_CHECK(cudaGraphExecDestroy(exec));
            CUDA_CHECK(cudaGraphDestroy(graph));
            CUDA_CHECK(cudaEventDestroy(start));
            CUDA_CHECK(cudaEventDestroy(stop));
            CUDA_CHECK(cudaStreamDestroy(stream));
        }
    }
}
