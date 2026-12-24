#pragma once

// One-launch gate+up product for the Muse IQ4_XS slice: both products use the ordinary
// J128/I128 process_tile, sequentially in one CTA, with the existing fused up epilogue. The
// accepted geometries are those where stream-K selects one block per output tile, so the
// arithmetic per output is unchanged. SM89 and route-qualification are enforced by the geometry
// predicate before this kernel is dispatched.

#include "ggml-cuda/mmq.cuh"

namespace ninfer::ops::gguf::detail {
namespace {

template <ggml_type type, int J>
static __device__ __forceinline__ void muse_dual_tile(
        const char * __restrict__ gate, const char * __restrict__ up,
        const int * __restrict__ y, float * __restrict__ gate_dst, int offset_x,
        int stride_row_x, int ncols_y, int stride_col_dst, int tile_x_max_i, int tile_y_max_j,
        int k_blocks, int * __restrict__ ids, block_q8_1_mmq * __restrict__ q8_tile) {
    mul_mat_q_process_tile<type, J, false, false, GGML_PREC_Q8, float, false, 0, false, false,
                           false, false>(
        gate, offset_x, y, ids, gate_dst, nullptr, nullptr, stride_row_x, ncols_y,
        stride_col_dst, tile_x_max_i, tile_y_max_j, 0, k_blocks);
    mul_mat_q_process_tile<type, J, false, false, GGML_PREC_Q8, float, false, 0, false, false,
                           false, true>(
        up, offset_x, y, ids, gate_dst, nullptr, nullptr, stride_row_x, ncols_y,
        stride_col_dst, tile_x_max_i, tile_y_max_j, 0, k_blocks, nullptr, 0, q8_tile);
}

template <ggml_type type, int J>
__global__ void __launch_bounds__(256, 1) muse_merged_gate_up_kernel(
        const char * __restrict__ gate, const char * __restrict__ up,
        const int * __restrict__ y, float * __restrict__ gate_dst, int stride_row_x,
        int ncols_y, int stride_col_dst, int rows, int columns, int k_blocks,
        block_q8_1_mmq * __restrict__ q8, int q8_columns, int q8_column_base) {
    constexpr int I = 128;
    extern __shared__ int data_mul_mat_q[];
    const int tid = int(threadIdx.y) * 32 + int(threadIdx.x);
    for (int j = tid; j < J; j += 256) { data_mul_mat_q[j] = j; }
    __syncthreads();

    const int it = int(blockIdx.x);
    const int jt = int(blockIdx.y);
    const int offset_y = jt * J * int(sizeof(block_q8_1_mmq) / sizeof(int));
    const int offset_dst = it * I + jt * J * stride_col_dst;
    const int offset_x = it * I * stride_row_x;
    const int tile_x_max_i = rows - it * I - 1;
    const int tile_y_max_j = columns - jt * J - 1;
    block_q8_1_mmq * q8_tile =
        q8 + std::size_t(it) * q8_columns + q8_column_base + jt * J;
    muse_dual_tile<type, J>(gate, up, y + offset_y, gate_dst + offset_dst, offset_x,
                            stride_row_x, ncols_y, stride_col_dst, tile_x_max_i, tile_y_max_j,
                            k_blocks, data_mul_mat_q, q8_tile);
}

} // namespace
} // namespace ninfer::ops::gguf::detail
