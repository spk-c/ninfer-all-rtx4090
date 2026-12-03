#include "core/paged_kv_copy.h"
#include "core/device.h"

#include <cuda_runtime.h>
#include <algorithm>
#include <cstdint>

namespace ninfer {
namespace {

constexpr unsigned kMaxPlanes = 96;
constexpr unsigned kThreads = 256;

struct PlaneCopy {
    unsigned char* destination;
    const unsigned char* source;
    std::uint64_t row_bytes;
    std::uint64_t head_pitch;
    unsigned heads;
};
struct CopyWork {
    PlaneCopy planes[kMaxPlanes];
};
// Keep by-value launch arguments within the traditional 4 KiB parameter limit.
static_assert(sizeof(CopyWork) < 4096);

__global__ void copy_kv_planes(const __grid_constant__ CopyWork work) {
    const PlaneCopy plane = work.planes[blockIdx.x];
    if (blockIdx.y >= plane.heads) { return; }
    const auto offset = std::uint64_t(blockIdx.y) * plane.head_pitch;
    auto* to = reinterpret_cast<uint4*>(plane.destination + offset);
    const auto* from = reinterpret_cast<const uint4*>(plane.source + offset);
    for (std::uint64_t i = threadIdx.x; i < plane.row_bytes / sizeof(uint4); i += blockDim.x) {
        to[i] = from[i];
    }
}

} // namespace

bool try_paged_kv_copy_sm89(std::span<const Tensor> planes, std::int32_t source,
                            std::int32_t destination, bool head_major, cudaStream_t stream) {
    if (planes.size() < 4 || planes.size() > kMaxPlanes || source < 0 ||
        destination < 0 || source == destination || stream == nullptr) {
        return false;
    }
    CopyWork work{};
    unsigned max_heads = 1;
    // Validate every plane before issuing the only launch. The existing Tensor
    // strides, rather than dtype-specific assumptions, define the copied bytes.
    for (std::size_t i = 0; i < planes.size(); ++i) {
        const Tensor& p = planes[i];
        const auto row = head_major ? p.nb[2] : p.nb[3];
        const auto pitch = head_major ? p.nb[3] : 0;
        const auto heads = head_major ? p.ne[3] : 1;
        const auto page_count = head_major ? p.ne[2] : p.ne[3];
        if (!p.data || row <= 0 || pitch < 0 || heads <= 0 || heads > 65535 ||
            source >= page_count || destination >= page_count ||
            (row % 16) != 0 || (pitch % 16) != 0 ||
            (reinterpret_cast<std::uintptr_t>(p.data) % 16) != 0 ||
            (head_major && pitch / row < page_count)) {
            return false;
        }
        auto* base = static_cast<unsigned char*>(p.data);
        work.planes[i] = {base + std::int64_t(destination) * row,
                          base + std::int64_t(source) * row,
                          static_cast<std::uint64_t>(row),
                          static_cast<std::uint64_t>(pitch), static_cast<unsigned>(heads)};
        max_heads = std::max(max_heads, static_cast<unsigned>(heads));
    }
    int device = 0, major = 0, minor = 0;
    CUDA_CHECK(cudaGetDevice(&device));
    CUDA_CHECK(cudaDeviceGetAttribute(&major, cudaDevAttrComputeCapabilityMajor, device));
    CUDA_CHECK(cudaDeviceGetAttribute(&minor, cudaDevAttrComputeCapabilityMinor, device));
    if (major != 8 || minor != 9) { return false; }
    copy_kv_planes<<<dim3(static_cast<unsigned>(planes.size()), max_heads), kThreads, 0, stream>>>(work);
    CUDA_CHECK(cudaGetLastError());
    return true;
}

} // namespace ninfer
