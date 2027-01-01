#pragma once

// Opt-in recovery for CUDA calls whose callers can discard partially written state.
// Never change CUDA_CHECK globally: an illegal access or other device fault is not an OOM.
#include "core/device_buffer.h"
#include "core/device_launch.h"
#include "core/host_memory.h"

#include <cuda_runtime.h>

#include <atomic>
#include <cstddef>
#include <string>

namespace ninfer {

// Distinguish opted-in recovery boundaries from arbitrary allocation errors inside an
// executor. The worker must not attempt recovery from an unknown partially updated subsystem.
class RecoverableDeviceMemoryExhausted : public DeviceMemoryExhausted {
public:
    using DeviceMemoryExhausted::DeviceMemoryExhausted;
};

// One-shot fault injection for these recovery boundaries, inert in production. The counter
// allows tests to fail after partial copies/fills; atomics also allow testing the engine worker.
enum class MemoryOperation { StateCopy, StateRestore, StateSync, StateReset, StallQuery, KvOwnerMap, Count };
inline std::atomic<int> memory_operation_faults[static_cast<int>(MemoryOperation::Count)]{
    -1, -1, -1, -1, -1, -1};

inline bool inject_memory_failure(MemoryOperation operation) noexcept {
    auto& count = memory_operation_faults[static_cast<int>(operation)];
    int remaining = count.load(std::memory_order_relaxed);
    while (remaining >= 0) {
        if (count.compare_exchange_weak(remaining, remaining - 1, std::memory_order_relaxed)) {
            return remaining == 0;
        }
    }
    return false;
}

// Only the allocation error is recoverable. Sample memory after clearing the reported error;
// diagnostics are best effort and must never introduce a second fatal CUDA check.
inline void check_device_memory(cudaError_t status, const char* operation,
                                std::size_t bytes = 0) {
    if (status == cudaSuccess) { return; }
    if (status != cudaErrorMemoryAllocation) { CUDA_CHECK(status); return; }
    (void)cudaGetLastError();
    std::string message = std::string(operation) + ": " + cudaGetErrorString(status) +
                          " (transfer/fill bytes=" + std::to_string(bytes);
    std::size_t free = 0, total = 0;
    if (cudaMemGetInfo(&free, &total) == cudaSuccess) {
        message += ", device free=" + std::to_string(free) + "/" + std::to_string(total);
    }
    if (const auto host = available_host_memory_bytes()) {
        message += ", host available=" + std::to_string(*host);
    }
    int device = 0;
    cudaDeviceProp props{};
    if (cudaGetDevice(&device) == cudaSuccess &&
        cudaGetDeviceProperties(&props, device) == cudaSuccess) {
        if (const auto pinned = pinnable_host_memory_bytes(props.luid)) {
            message += ", pinnable budget estimate=" + std::to_string(*pinned);
        }
    }
    (void)cudaGetLastError();
    throw RecoverableDeviceMemoryExhausted(message + ")");
}

template <typename Call>
inline cudaError_t memory_operation(MemoryOperation operation, Call&& call) {
    return inject_memory_failure(operation) ? cudaErrorMemoryAllocation : call();
}

} // namespace ninfer
