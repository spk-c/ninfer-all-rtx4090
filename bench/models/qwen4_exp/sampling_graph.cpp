// Compare ordinary stochastic sampling on identical BF16 vocabulary rows.
#include "core/device_buffer.h"
#include "core/device_launch.h"
#include "ninfer/ops/sampling.h"
#include <algorithm>
#include <cstdio>
#include <vector>
#include <random>
using namespace ninfer;

int main() {
    int devices = 0;
    if (cudaGetDeviceCount(&devices) != cudaSuccess || !devices) return 77;
    constexpr int vocab = 248077, stride = 248320, calls = 32;
    std::mt19937 rng(42);
    for (int batch : {1, 2, 8}) {
        std::vector<std::uint16_t> logits(std::size_t(stride) * batch);
        for (auto& bits : logits) bits = std::uint16_t(0x3c00 + rng() % 1024);
        DeviceBuffer dlogits(logits.size() * 2), dconfig(batch * sizeof(ops::SamplingConfig)),
            dposition(batch * 4), dout(batch * 4);
        CUDA_CHECK(cudaMemcpy(dlogits.p, logits.data(), logits.size() * 2, cudaMemcpyHostToDevice));
        CUDA_CHECK(cudaMemset(dposition.p, 0, batch * 4));
        Tensor l(dlogits.p, DType::BF16, {stride, batch}), out(dout.p, DType::I32, {batch});
        Tensor pos(dposition.p, DType::I32, {batch});
        WorkspaceArena workspace(ops::sampling_workspace_capacity_bytes(vocab, batch, batch));
        cudaStream_t stream{};
        cudaEvent_t start{}, stop{};
        CUDA_CHECK(cudaStreamCreateWithFlags(&stream, cudaStreamNonBlocking));
        CUDA_CHECK(cudaEventCreate(&start));
        CUDA_CHECK(cudaEventCreate(&stop));
        for (int cap : {1, 20, 64}) {
            std::vector<ops::SamplingConfig> cfg(batch);
            for (int row = 0; row < batch; ++row) {
                cfg[row].temperature = 0.6f;
                cfg[row].top_k = cap;
                cfg[row].top_p = 0.95f;
                cfg[row].seed = 42 + row;
            }
            CUDA_CHECK(cudaMemcpy(dconfig.p, cfg.data(), batch * sizeof(cfg[0]), cudaMemcpyHostToDevice));
            const auto sample = [&] {
                ops::sample(l, out, vocab, static_cast<const ops::SamplingConfig*>(dconfig.p),
                            pos, ops::kSamplePurposeDecode, workspace, stream);
            };
            sample();
            CUDA_CHECK(cudaStreamSynchronize(stream));
            cudaGraph_t graph{};
            cudaGraphExec_t exec{};
            CUDA_CHECK(cudaStreamBeginCapture(stream, cudaStreamCaptureModeThreadLocal));
            for (int i = 0; i < calls; ++i) sample();
            CUDA_CHECK(cudaStreamEndCapture(stream, &graph));
            CUDA_CHECK(cudaGraphInstantiate(&exec, graph, 0));
            for (int i = 0; i < 10; ++i) CUDA_CHECK(cudaGraphLaunch(exec, stream));
            CUDA_CHECK(cudaStreamSynchronize(stream));
            std::vector<float> results;
            for (int i = 0; i < 33; ++i) {
                CUDA_CHECK(cudaEventRecord(start, stream));
                CUDA_CHECK(cudaGraphLaunch(exec, stream));
                CUDA_CHECK(cudaEventRecord(stop, stream));
                CUDA_CHECK(cudaEventSynchronize(stop));
                float ms = 0;
                CUDA_CHECK(cudaEventElapsedTime(&ms, start, stop));
                results.push_back(ms * 1000 / calls);
            }
            std::sort(results.begin(), results.end());
            std::vector<int> tokens(batch);
            CUDA_CHECK(cudaMemcpy(tokens.data(), dout.p, batch * 4, cudaMemcpyDeviceToHost));
            std::printf("batch=%d cap=%d median_us=%.3f p95_us=%.3f tokens=", batch, cap, results[16], results[31]);
            for (int token : tokens) std::printf("%d,", token);
            std::puts("");
            CUDA_CHECK(cudaGraphExecDestroy(exec));
            CUDA_CHECK(cudaGraphDestroy(graph));
        }
        CUDA_CHECK(cudaEventDestroy(start));
        CUDA_CHECK(cudaEventDestroy(stop));
        CUDA_CHECK(cudaStreamDestroy(stream));
    }
}
