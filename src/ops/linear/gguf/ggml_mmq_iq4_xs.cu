// The integer tensor-core product for one block type, in its own unit so the heavy template builds in
// parallel with the others.
#include "ggml_bridge_mmq.cuh"
#include "muse_merged_gate_up.cuh"

namespace ninfer::ops::gguf::detail {
namespace {

template <ggml_type type>
bool muse_merged_geometry(int rows, int columns, int k, MatrixLaunch& launch) {
    return muse_swiglu_geometry<type>(rows, columns, k, launch) &&
           launch.blocks == launch.row_tiles * launch.column_tiles;
}

} // namespace

bool muse_merged_gate_up_supported_impl(int rows, int columns, int k) {
    MatrixLaunch launch;
    return muse_merged_geometry<GGML_TYPE_IQ4_XS>(rows, columns, k, launch);
}

void muse_merged_gate_up_impl(const void* gate_weight, const void* up_weight, int rows, int k,
                              const void* activation, int columns, float* gate_plane,
                              int gate_stride, void* q8, int q8_columns, int q8_column_base,
                              cudaStream_t stream) {
    MatrixLaunch launch;
    if (!muse_merged_geometry<GGML_TYPE_IQ4_XS>(rows, columns, k, launch) ||
        gate_stride < rows || gate_stride % 4 != 0 || q8_columns < columns ||
        q8_column_base < 0 || q8_column_base > q8_columns - columns) {
        throw std::invalid_argument("gguf muse merged gate/up product: unsupported geometry");
    }
    static std::once_flag raised[16];
    int device = 0;
    check(cudaGetDevice(&device), "device");
    std::call_once(raised[device & 15], [&] {
        check(cudaFuncSetAttribute(muse_merged_gate_up_kernel<GGML_TYPE_IQ4_XS, 128>,
                                   cudaFuncAttributeMaxDynamicSharedMemorySize,
                                   static_cast<int>(launch.shared)),
              "muse merged gate/up shared memory");
    });
    const dim3 grid(launch.row_tiles, launch.column_tiles, 1);
    const dim3 block(32, 8, 1);
    muse_merged_gate_up_kernel<GGML_TYPE_IQ4_XS, 128><<<grid, block, launch.shared, stream>>>(
        static_cast<const char*>(gate_weight), static_cast<const char*>(up_weight),
        static_cast<const int*>(activation), gate_plane, k / 256, columns, gate_stride, rows,
        columns, k / 256, static_cast<block_q8_1_mmq*>(q8), q8_columns, q8_column_base);
    check(cudaGetLastError(), "muse merged gate/up launch");
}

} // namespace ninfer::ops::gguf::detail

NINFER_GGUF_MATRIX_INSTANCE(GGML_TYPE_IQ4_XS);

template bool ninfer::ops::gguf::detail::matrix_product_swiglu_supported_impl<GGML_TYPE_IQ4_XS>(
    int, int, int);

template void ninfer::ops::gguf::detail::matrix_product_swiglu_impl<GGML_TYPE_IQ4_XS>(
    const void*, std::int64_t, int, int, const void*, int, const float*, std::int64_t, void*, int,
    int, cudaStream_t);
