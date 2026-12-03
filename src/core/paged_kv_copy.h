#pragma once

#include "core/tensor.h"
#include <cuda_runtime_api.h>
#include <cstdint>
#include <span>

namespace ninfer {

// Experimental one-page copy for ordinary single-device KV planes. Caller must
// have validated the handles, device ownership, residency and absence of residue
// splitting. Returns false before any submission when the geometry is unsupported.
// CUDA errors after submission are propagated, never retried as another copy.
[[nodiscard]] bool try_paged_kv_copy_sm89(std::span<const Tensor> planes,
                                         std::int32_t source, std::int32_t destination,
                                         bool head_major, cudaStream_t stream);

} // namespace ninfer
