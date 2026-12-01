# SM89 IQ3 activation-only staging probe (experimental)

This branch is an opt-in research prototype, not a released optimization.
Build the isolated CUDA probe from a native x64 Visual Studio developer
environment with CUDA 13.4. Use an idle single RTX 4090, not a GPU running
a production server. From the repository root:

```bat
nvcc -arch=sm_89 -std=c++20 -O3 -DNINFER_SM8X_COMPAT=1 -DNINFER_TIER_AMPERE=1 -DNINFER_TMA_STAGED_DESCRIPTORS=1 -DNOMINMAX -DWIN32_LEAN_AND_MEAN --extended-lambda -Xcompiler=/MD,/Zc:preprocessor,/Zc:__cplusplus,/utf-8 -Ithird_party/ggml-quants/include -Ithird_party/ggml-quants/src -Ithird_party/ggml-quants/src/ggml-cuda bench/ops/iq3_activation_staging_sm89.cu -o iq3_activation_probe.exe
iq3_activation_probe.exe
```

The probe directly launches the original and new vendored MMQ kernels,
using the same stream-K partition and fixup. It generates deterministic
packed IQ3 weights with finite scales and D4 Q8 activations. It compares
all FP32 output bits and rejects nonfinite values. After warmup, it alternates
12 CUDA-event samples per route for each of twelve shape/format cases.
The memory-set operation between samples is outside the timing.
This is a same-arithmetic equivalence screen, not an independent FP64
quantization oracle or BF16 epilogue, graph, tail, or production workload
qualification.

The experimental production dispatch is disabled by default. In a separate
native SM89 build of this branch, set `NINFER_IQ3_ACTIVATION_STAGE=1` before
starting the process. The setting is read once per relevant template path.
It only considers IQ3_S/IQ3_XXS, J=128, aligned activation addresses, aligned
row and K geometry, and column counts >=1024 divisible by 128. It uses
the original route when the extra shared memory does not fit. No new weight
layout, quantization, or MoE dispatch is introduced. There is no new default
profile, calibration key, or portable package.

Before any merge, qualify all store/accumulate/partial paths, stream-K and
graph replay with independent reference checks and sanitizer where supported;
run repeated matched realistic agent sessions and long-context tests;
verify default-off behavior and a standard clean full build. Do not treat
a local incremental DLL link or a synthetic speedup as release qualification.
