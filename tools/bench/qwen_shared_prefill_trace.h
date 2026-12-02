#pragma once
// Opt-in diagnostics on synthetic shared-prefill fixtures. Synchronous D2H copies
// perturb execution. Never use these traces to measure throughput.
#include "core/tensor.h"
#include <cuda_runtime.h>
#include <atomic>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace ninfer::diagnostic {
inline std::uint64_t shared_prefill_trace_id() noexcept {
    static std::atomic<std::uint64_t> next{0};
    return next++;
}

inline void shared_prefill_trace(const char* root, std::uint64_t pass,
                                 std::uint32_t layer, std::string_view stage,
                                 const Tensor& value, cudaStream_t stream,
                                 const char* filename = "layers.jsonl") {
    if (!root || !*root) return;
    cudaStreamCaptureStatus capture;
    if (cudaStreamIsCapturing(stream, &capture) != cudaSuccess ||
        capture != cudaStreamCaptureStatusNone) {
        throw std::runtime_error("shared-prefill trace requires eager execution");
    }
    if (!value.is_contiguous() || value.ne[0] <= 0 || value.ne[1] <= 0 ||
        value.ne[2] != 1 || value.ne[3] != 1 ||
        value.bytes() % static_cast<std::size_t>(value.ne[1]) != 0) {
        throw std::runtime_error("invalid shared-prefill trace tensor");
    }
    const auto columns = static_cast<std::size_t>(value.ne[1]);
    const auto column_bytes = value.bytes() / columns;
    std::vector<std::uint8_t> bytes(value.bytes());
    if (cudaMemcpyAsync(bytes.data(), value.data, bytes.size(), cudaMemcpyDeviceToHost, stream)
            != cudaSuccess || cudaStreamSynchronize(stream) != cudaSuccess) {
        throw std::runtime_error("shared-prefill trace transfer failed");
    }
    const auto path = std::filesystem::path(root);
    std::filesystem::create_directories(path);
    std::ofstream out(path / filename, std::ios::app);
    out << "{\"pass\":" << pass << ",\"layer\":" << layer << ",\"stage\":\""
        << stage << "\",\"columns\":" << columns << ",\"column_bytes\":" << column_bytes
        << ",\"hashes\":[";
    for (std::size_t column = 0; column < columns; ++column) {
        // Stable FNV-1a fingerprints of each column. No tensor bytes are written to disk.
        std::uint64_t hash = 14695981039346656037ULL;
        for (std::size_t i = 0; i < column_bytes; ++i) {
            hash ^= bytes[column * column_bytes + i];
            hash *= 1099511628211ULL;
        }
        if (column) out << ',';
        out << '"' << std::hex << hash << std::dec << '"';
    }
    out << "]}\n";
    if (!out) throw std::runtime_error("shared-prefill trace write failed");
}
} // namespace ninfer::diagnostic
