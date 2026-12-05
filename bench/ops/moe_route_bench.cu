#include "ninfer/ops/moe_route.h"

#include "ninfer_bench_common.h"

#include <array>
#include <cstdio>
#include <exception>

namespace {

using namespace ninfer;

constexpr int kHidden = 2048, kExperts = 256, kTop = 8, kLayers = 40;
constexpr std::size_t kRouterElements = std::size_t(kHidden) * kExperts;

void measure(int tokens, bool fused, const DeviceBuffer& routers, const DeviceBuffer& gates,
             DeviceBuffer& flush, cudaStream_t stream) {
    auto activation = bench::make_bf16(std::size_t(kHidden) * tokens);
    DeviceBuffer ids(tokens * kTop * sizeof(std::int32_t));
    DeviceBuffer weights(tokens * kTop * sizeof(float));
    DeviceBuffer shared(tokens * sizeof(float));
    DeviceBuffer counter(sizeof(std::uint32_t));
    counter.fill(0);
    CUDA_CHECK(cudaDeviceSynchronize());

    WorkspaceArena work(ops::moe_route_workspace_bytes(tokens, kExperts));
    const Tensor x(activation.p, DType::BF16, {kHidden, tokens});
    Tensor out_ids(ids.p, DType::I32, {kTop, tokens});
    Tensor out_weights(weights.p, DType::FP32, {kTop, tokens});
    Tensor out_shared(shared.p, DType::FP32, {tokens});
    auto* done = fused ? static_cast<std::uint32_t*>(counter.p) : nullptr;

    // A replay touches a different router for every layer of an A3B token.
    bench::TimedGraph graph;
    const auto launch = [&](cudaStream_t route_stream) {
        for (int layer = 0; layer < kLayers; ++layer) {
            const Tensor router(static_cast<std::uint16_t*>(routers.p) + layer * kRouterElements,
                                DType::BF16, {kHidden, kExperts});
            const Tensor gate(static_cast<std::uint16_t*>(gates.p) + layer * kHidden,
                              DType::BF16, {kHidden});
            ops::moe_route(x, router, gate, work, out_ids, out_weights, out_shared, route_stream,
                           done);
        }
    };
    // Let the wider cuBLAS path create its handle before capture.
    launch(stream);
    CUDA_CHECK(cudaStreamSynchronize(stream));
    graph.capture(stream, launch);
    const auto warm = bench::measure_graph(graph, stream, 10, 40);
    const auto cold = bench::measure_cold_graph(graph, flush, stream, 10, 40);
    std::printf("%d,%s,%zu,%.3f,%.3f,%.3f,%.3f\n", tokens, fused ? "counter" : "separate",
                graph.nodes(), warm.median_us / kLayers, warm.p95_us / kLayers,
                cold.median_us / kLayers, cold.p95_us / kLayers);
}

} // namespace

int main() {
    try {
        const auto routers = bench::make_bf16(kLayers * kRouterElements, 0x617264U);
        const auto gates = bench::make_bf16(kLayers * kHidden, 0x326761U);
        DeviceBuffer flush(128ULL << 20);
        flush.fill(0);
        cudaStream_t stream = nullptr;
        CUDA_CHECK(cudaStreamCreate(&stream));
        std::puts("tokens,selector,graph_nodes,warm_p50_us,warm_p95_us,cold_p50_us,cold_p95_us");
        for (int tokens : std::array{1, 2, 4, 8, 9}) {
            measure(tokens, false, routers, gates, flush, stream);
            if (tokens <= 8) { measure(tokens, true, routers, gates, flush, stream); }
        }
        CUDA_CHECK(cudaStreamDestroy(stream));
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "ninfer_moe_route_bench: %s\n", error.what());
        return 1;
    }
}
