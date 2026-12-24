#include "models/qwen4_exp/snapshot_copy.h"
#include "cuda_availability.h"

#include <cuda_runtime.h>

#include <cstdio>
#include <limits>
#include <string>

namespace {

using ninfer::models::qwen4_exp::detail::reset_snapshot_copy_faults;
using ninfer::models::qwen4_exp::detail::snapshot_copy_async;
using ninfer::models::qwen4_exp::detail::snapshot_copy_faults;
using ninfer::models::qwen4_exp::detail::snapshot_copy_result;
using ninfer::models::qwen4_exp::detail::snapshot_synchronize;

bool check(bool value, const char* message) {
    if (value) { return true; }
    std::fprintf(stderr, "FAIL: %s\n", message);
    return false;
}

} // namespace

int main() {
    // Probe CUDA before exercising error handling, which itself calls the CUDA runtime.
    int devices = 0;
    const cudaError_t count_error = cudaGetDeviceCount(&devices);
    if (ninfer::test::cuda_unavailable(count_error) ||
        (count_error == cudaSuccess && devices == 0)) {
        std::printf("SKIP: no usable CUDA device for snapshot fault injection\n");
        return 77;
    }
    if (!check(count_error == cudaSuccess, "CUDA device discovery failed")) { return 1; }


    int failures = 0;
    bool success_throw = false;
    try {
        snapshot_copy_result(cudaSuccess, "cudaMemcpyAsync");
    } catch (...) { success_throw = true; }
    failures += !check(!success_throw, "a successful snapshot copy result must not throw");

    bool allocation_throw = false;
    bool allocation_message = false;
    try {
        snapshot_copy_result(cudaErrorMemoryAllocation, "cudaMemcpyAsync");
    } catch (const ninfer::DeviceMemoryExhausted& error) {
        allocation_throw   = true;
        allocation_message = std::string(error.what()).find("cudaMemcpyAsync") != std::string::npos;
    } catch (...) {}
    failures += !check(allocation_throw,
                       "a snapshot allocation failure must raise DeviceMemoryExhausted");
    failures += !check(allocation_message, "the snapshot error must name the failing operation");

    constexpr std::size_t kBytes = 4096;
    void* device = nullptr;
    void* host   = nullptr;
    cudaError_t status = cudaMalloc(&device, kBytes);
    failures += !check(status == cudaSuccess, "device allocation for fault injection failed");
    if (status == cudaSuccess) {
        status = cudaMallocHost(&host, kBytes);
        failures += !check(status == cudaSuccess, "host allocation for fault injection failed");
    }
    if (device != nullptr && host != nullptr) {
        // cudaMemcpyAsync succeeds twice, then fails on the third partial copy.
        reset_snapshot_copy_faults();
        snapshot_copy_faults().fail_copy_at = 2;
        bool copy_threw = false;
        try {
            snapshot_copy_async(device, host, kBytes / 4, nullptr);
            snapshot_copy_async(static_cast<char*>(device) + kBytes / 4, host, kBytes / 4, nullptr);
            snapshot_copy_async(static_cast<char*>(device) + kBytes / 2, host, kBytes / 4, nullptr);
        } catch (const ninfer::DeviceMemoryExhausted&) { copy_threw = true; }
        failures += !check(copy_threw && snapshot_copy_faults().copy_successes == 2,
                           "copy fault injection did not fail after two successful partial copies");
        reset_snapshot_copy_faults();
        failures += !check(cudaStreamSynchronize(nullptr) == cudaSuccess,
                           "the two partial copies did not drain after injected copy failure");

        // All copies succeed, then the synchronization itself fails before waiting.
        reset_snapshot_copy_faults();
        snapshot_copy_async(device, host, kBytes / 4, nullptr);
        snapshot_copy_async(static_cast<char*>(device) + kBytes / 4, host, kBytes / 4, nullptr);
        snapshot_copy_faults().fail_sync_at = 0;
        bool sync_threw = false;
        try {
            snapshot_synchronize(nullptr);
        } catch (const ninfer::DeviceMemoryExhausted&) { sync_threw = true; }
        failures += !check(sync_threw && snapshot_copy_faults().copy_successes == 2,
                           "sync fault injection did not fail after successful partial copies");
        reset_snapshot_copy_faults();
        failures += !check(cudaStreamSynchronize(nullptr) == cudaSuccess,
                           "the stream did not drain after injected synchronization failure");
        (void)cudaGetLastError();
    }
    if (host != nullptr) { (void)cudaFreeHost(host); }
    if (device != nullptr) { (void)cudaFree(device); }
    return failures == 0 ? 0 : 1;
}
