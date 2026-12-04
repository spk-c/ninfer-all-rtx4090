// Compare single-token QSA append graph nodes and GPU time before/after fusion.
#include "core/device_buffer.h"
#include "core/device_launch.h"
#include "ninfer/ops/qsa_indexer.h"
#include <algorithm>
#include <cstdio>
#include <vector>

using namespace ninfer;

int main() {
    int devices = 0;
    if (cudaGetDeviceCount(&devices) != cudaSuccess || !devices) return 77;
    DeviceBuffer projection(640 * 2), norm(128 * 4), tail(128 * 3 * 4),
        pooled(128 * 1024 * 4), position(4);
    CUDA_CHECK(cudaMemset(projection.p, 0, 640 * 2));
    CUDA_CHECK(cudaMemset(norm.p, 0, 128 * 4));
    CUDA_CHECK(cudaMemset(tail.p, 0, 128 * 3 * 4));
    Tensor p(projection.p, DType::BF16, {640, 1}), n(norm.p, DType::FP32, {128});
    Tensor t(tail.p, DType::FP32, {128, 3}), k(pooled.p, DType::FP32, {128, 1024});
    Tensor pos(position.p, DType::I32, {1});
    ops::QsaIndexerWeights weights{nullptr, &n};
    cudaStream_t stream{};
    cudaEvent_t start{}, stop{};
    CUDA_CHECK(cudaStreamCreateWithFlags(&stream, cudaStreamNonBlocking));
    CUDA_CHECK(cudaEventCreate(&start));
    CUDA_CHECK(cudaEventCreate(&stop));
    constexpr int calls = 256;
    for (int slot = 0; slot < 4; ++slot) {
        const int first = 2048 + slot;
        CUDA_CHECK(cudaMemcpy(position.p, &first, 4, cudaMemcpyHostToDevice));
        const auto append = [&] {
            ops::qsa_indexer_append(p, pos, weights, 1e-6f, {}, k, t, stream);
        };
        append();
        CUDA_CHECK(cudaStreamSynchronize(stream));
        cudaGraph_t graph{};
        cudaGraphExec_t exec{};
        CUDA_CHECK(cudaStreamBeginCapture(stream, cudaStreamCaptureModeThreadLocal));
        for (int i = 0; i < calls; ++i) append();
        CUDA_CHECK(cudaStreamEndCapture(stream, &graph));
        std::size_t nodes = 0;
        CUDA_CHECK(cudaGraphGetNodes(graph, nullptr, &nodes));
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
        std::printf("slot=%d nodes/call=%.1f median_us=%.4f p95_us=%.4f\n",
                    slot, double(nodes) / calls, results[16], results[31]);
        CUDA_CHECK(cudaGraphExecDestroy(exec));
        CUDA_CHECK(cudaGraphDestroy(graph));
    }
    CUDA_CHECK(cudaEventDestroy(start));
    CUDA_CHECK(cudaEventDestroy(stop));
    CUDA_CHECK(cudaStreamDestroy(stream));
}
