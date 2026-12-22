#include "ninfer/ops/nvfp4_decode.h"
#include "ops/linear/nvfp4/nvfp4_format.h"
#include "ops/linear/sm70/sm70_small.h"
#include "ops/linear/sm70/sm70_project.h"
#include <algorithm>
#include "ops/linear/nvfp4/nvfp4_dispatch.h"
#include "ops/linear/nvfp4/nvfp4_instances.cuh"
#include "ops/linear/nvfp4/nvfp4_launch_unified.cuh"

#include <stdexcept>

namespace ninfer::ops::detail {
namespace {
using namespace unified;

// The [5120,17408] table's A16 schedules without its compile-time K: a tensor-parallel rank's
// share of a projection, whose rows and K come from the operands. Its GEMV and SIMT routes need a
// static K, so T = 1..8 take the first sliced-K schedule.
using Sliced8  = Nvfp4SlicedInstance<8, 4, 2>;
using Sliced16 = Nvfp4SlicedInstance<16, 4, 2>;
using Sliced32 = Nvfp4SlicedInstance<32, 4, 1>;
using Sliced64 = Nvfp4SlicedInstance<64, 2, 2>;
using Mma128   = Nvfp4A16MmaSchedule<32, 64, 128, 32, 16, 2, 2>;
using MmaWide  = Nvfp4A16MmaSchedule<64, 128, 64, 64, 16, 2, 2>;

static_assert(kNvfp4ShareUnits.rows % Sliced8::kBlockRows == 0 &&
              kNvfp4ShareUnits.rows % Mma128::kBlockRows == 0 &&
              kNvfp4ShareUnits.rows % MmaWide::kBlockRows == 0);
static_assert(kNvfp4ShareUnits.columns % Sliced8::kBlockK == 0 &&
              kNvfp4ShareUnits.columns % Sliced64::kBlockK == 0 &&
              kNvfp4ShareUnits.columns % Mma128::kBlockK == 0 &&
              kNvfp4ShareUnits.columns % MmaWide::kBlockK == 0);

template <class Output>
void launch(const Tensor& x, const Weight& w, Output output, cudaStream_t stream) {
    const auto p     = nvfp4_a16_operands(x, w);
    const int tokens = x.ne[1];
    const LinearIdentityEpilogue epilogue{};
    if (tokens <= 8) return launch_nvfp4_a16_sliced_k_mma<Sliced8>(p, output, epilogue, stream);
    if (tokens <= 16) return launch_nvfp4_a16_sliced_k_mma<Sliced16>(p, output, epilogue, stream);
    if (tokens <= 32) return launch_nvfp4_a16_sliced_k_mma<Sliced32>(p, output, epilogue, stream);
    if (tokens <= 64) return launch_nvfp4_a16_sliced_k_mma<Sliced64>(p, output, epilogue, stream);
    if (tokens <= 128) return launch_nvfp4_a16_mma<Mma128>(p, output, epilogue, stream);
    launch_nvfp4_a16_mma<MmaWide>(p, output, epilogue, stream);
}

} // namespace

void nvfp4_general_a16(const Tensor& x, const Weight& w, Tensor& out, cudaStream_t stream) {
    if (w.n % kNvfp4ShareUnits.rows != 0 || w.k % kNvfp4ShareUnits.columns != 0) {
        throw std::invalid_argument("nvfp4 linear: a runtime shape needs N a multiple of 128 and "
                                    "K of 256");
    }
    if (out.dtype == DType::FP32) {
        launch(x, w, LinearFp32Output{static_cast<float*>(out.data), w.n}, stream);
    } else {
        launch(x, w, LinearBf16Output{static_cast<__nv_bfloat16*>(out.data), w.n}, stream);
    }
}

} // namespace ninfer::ops::detail

namespace ninfer::ops {


namespace {
using namespace detail;
using namespace detail::unified;

// Match the static-K GEMV above. Each lane multiplies the same 16 consecutive
// weights, with the scale applied before each FMA. It keeps four sums per
// token and adds them in the same order before the warp reduction.
template <int K, int Width>
void decode_tile(const Nvfp4A16Operands& p, LinearFp32Output out, cudaStream_t stream) {
    constexpr bool down   = K == 19968;
    constexpr bool direct = down || Width == 16;
    using Tile = Nvfp4A16SimtSchedule<
        down ? 8 : 4, 1, 2, 16, down && Width == 8 ? 4 : 8, 4,
        Nvfp4SimtActivationAccess::TokenPacked,
        direct ? Nvfp4ScaleAccess::Direct : Nvfp4ScaleAccess::StagedRaw,
        Nvfp4CodeCache::Streaming, 1,
        direct ? Nvfp4SimtBlockOrder::TokenTilesContiguous : Nvfp4SimtBlockOrder::RowsContiguous, 1>;
    launch_nvfp4_a16_simt<Nvfp4ScheduleInstance<Tile, K, Width, true>>(
        p, out, LinearIdentityEpilogue{}, stream);
}

template <int K, int Capacity, int Tile>
void decode_tail(const Nvfp4A16Operands& p, LinearFp32Output out, cudaStream_t stream) {
    using Tail = Nvfp4A16SimtSchedule<
        4, 1, 2, 16, Tile, 4, Nvfp4SimtActivationAccess::TokenPacked, Nvfp4ScaleAccess::Direct,
        Nvfp4CodeCache::Streaming, 1, Nvfp4SimtBlockOrder::TokenTilesContiguous, 1>;
    launch_nvfp4_a16_simt<Nvfp4ScheduleInstance<Tail, K, Capacity>>(
        p, out, LinearIdentityEpilogue{}, stream);
}

template <int K>
void decode_columns(Nvfp4A16Operands p, LinearFp32Output out, cudaStream_t stream) {
    // A long copy can use several full tiles and one masked tail.
    int remaining = p.tokens;
    while (remaining >= 16) {
        p.tokens = 16;
        decode_tile<K, 16>(p, out, stream);
        remaining -= 16;
        p.x += 16 * K;
        out.data += std::size_t(16) * out.rows;
    }
    if (!remaining) { return; }
    p.tokens = remaining;
    if (remaining == 8) { return decode_tile<K, 8>(p, out, stream); }
    // Each token tile streams the weights again. Bound the grid to the live
    // tiles and reuse the weights across up to eight tokens per block.
    if (remaining <= 2) { return decode_tail<K, 2, 2>(p, out, stream); }
    if (remaining <= 4) { return decode_tail<K, 4, 4>(p, out, stream); }
    if (remaining < 8) { return decode_tail<K, 8, 8>(p, out, stream); }
    if (remaining <= 12) { return decode_tail<K, 12, 4>(p, out, stream); }
    decode_tail<K, 16, 8>(p, out, stream);
}
} // namespace

void nvfp4_decode_rows(const Tensor& x, const Weight& w, Tensor& out, cudaStream_t stream) {
    detail::validate_nvfp4_weight(w, "NVFP4 decode");
    if (x.dtype != DType::BF16 || out.dtype != DType::FP32 ||
        !x.is_contiguous() || !out.is_contiguous() || x.ne[0] != w.k || out.ne[0] != w.n ||
        x.ne[1] <= 0 || out.ne[1] != x.ne[1] || x.ne[2] != 1 || x.ne[3] != 1 ||
        out.ne[2] != 1 || out.ne[3] != 1 || out.data == nullptr) {
        throw std::invalid_argument("NVFP4 decode requires BF16 [K,T] and FP32 [N,T]");
    }
    if (w.k != 4096 && w.k != 6656 && w.k != 19968) {
        throw std::invalid_argument("NVFP4 decode requires K of 4096, 6656 or 19968");
    }
    // Pascal, Volta and Turing use the small-column products even for a single token.
    // Keep Volta's one-tile warp count and direct BF16 input path. On Pascal
    // this also avoids the large accumulator array of the 16-column kernel.
    if (detail::sm70::covers(w, x.ne[1])) {
        detail::sm70::Destination dst{nullptr, w.n, 0, 0, w.n, false, static_cast<float*>(out.data)};
        const auto project = detail::sm70::small_project;
        for (int first = 0; first < x.ne[1]; first += detail::sm70::kSmallDirectTokens) {
            const int count = std::min(detail::sm70::kSmallDirectTokens, x.ne[1] - first);
            Tensor tile(static_cast<__nv_bfloat16*>(x.data) + std::size_t(first) * w.k,
                        DType::BF16, {w.k, count});
            project(detail::sm70::small_direct(tile), w, {&dst, 1}, stream);
            dst.fp32 += std::size_t(count) * w.n;
        }
        return;
    }
    const auto p = detail::unified::nvfp4_a16_operands(x, w);
    const detail::LinearFp32Output dst{static_cast<float*>(out.data), w.n};
    switch (w.k) {
    case 4096: return decode_columns<4096>(p, dst, stream);
    case 6656: return decode_columns<6656>(p, dst, stream);
    case 19968: return decode_columns<19968>(p, dst, stream);
    }
}
} // namespace ninfer::ops
