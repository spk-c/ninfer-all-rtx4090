#pragma once

// The prefix/context image of a Qwen3.8-Flash-Next or dense Qwen4 sequence is optional: a
// transient CUDA allocation failure while it is copied must not terminate the process. Map that
// one recoverable error to DeviceMemoryExhausted so the engine can drop the image and continue;
// every other CUDA error keeps its fatal CUDA_CHECK contract.

#include "core/device_buffer.h"
#include "core/device_launch.h"
#include "core/device_wait.h"

#include <cuda_runtime.h>

#include <cstddef>
#include <limits>
#include <string>

namespace ninfer::models::qwen4_exp::detail {

inline void snapshot_copy_result(cudaError_t error, const char* operation) {
    if (error == cudaSuccess) { return; }
    if (error == cudaErrorMemoryAllocation) {
        (void)cudaGetLastError();
        throw DeviceMemoryExhausted(std::string("qwen4_exp snapshot ") + operation +
                                    ": " + cudaGetErrorString(error));
    }
    CUDA_CHECK(error);
}

// Deterministic test-only fault injection. Counts successful calls and fails before the call whose
// zero-based index equals the selected limit, so a test can fail after any number of partial
// copies. The default limits are inert for production. Tests are single-threaded while they use it.
struct SnapshotCopyFaults {
    std::size_t copy_successes = 0;
    std::size_t sync_successes = 0;
    std::size_t fail_copy_at   = std::numeric_limits<std::size_t>::max();
    std::size_t fail_sync_at   = std::numeric_limits<std::size_t>::max();
};

inline SnapshotCopyFaults& snapshot_copy_faults() noexcept {
    static SnapshotCopyFaults faults;
    return faults;
}

inline void reset_snapshot_copy_faults() noexcept { snapshot_copy_faults() = SnapshotCopyFaults{}; }

inline void snapshot_copy_async(void* dst, const void* src, std::size_t bytes,
                                cudaStream_t stream) {
    auto& faults = snapshot_copy_faults();
    if (faults.copy_successes == faults.fail_copy_at) {
        throw DeviceMemoryExhausted("qwen4_exp snapshot cudaMemcpyAsync: injected allocation "
                                    "failure");
    }
    const cudaError_t error = cudaMemcpyAsync(dst, src, bytes, cudaMemcpyDefault, stream);
    if (error == cudaSuccess) { ++faults.copy_successes; }
    snapshot_copy_result(error, "cudaMemcpyAsync");
}

inline void snapshot_synchronize(cudaStream_t stream) {
    auto& faults = snapshot_copy_faults();
    if (faults.sync_successes == faults.fail_sync_at) {
        throw DeviceMemoryExhausted("qwen4_exp snapshot cudaStreamSynchronize: injected "
                                    "synchronization failure");
    }
    const cudaError_t error = ninfer::wait_for_stream(stream);
    if (error == cudaSuccess) { ++faults.sync_successes; }
    snapshot_copy_result(error, "cudaStreamSynchronize");
}

} // namespace ninfer::models::qwen4_exp::detail
