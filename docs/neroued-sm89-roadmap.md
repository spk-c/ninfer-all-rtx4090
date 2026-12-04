# Neroued backports for RTX 4090 (SM89)

Baseline: Wavecut `fe59ac4e`, RTX 4090 `8c4b4328`, Neroued `85ccbb83` (2026-12-04).
Neroued targets SM120a/SM121a and has diverged from our runtime. Port contracts and
measured improvements, not entire commits. Preserve Windows and Linux, CUDA 12.9/13.4,
GGUF/IQ and legacy v3 artifacts.

## Phase 1: memory and CPU

- [x] Audit PLE placement: our Qwen4 already supports `--ngram-residency ram|ram-hot|disk`.
  Preserve its compact IQ4_NL/Q8_0/FP8/BF16 rows and existing lookahead.
- [x] Release startup read workers after loading a fully resident table; bypass I/O bookkeeping
  for RAM reads. Native tests cover all residency and I/O combinations, split tables, counters,
  repeated, empty and rejected batches. No token/s claim until a model benchmark.
- [x] Expire stale MTP widening confidence and require fresh consecutive successes. Inspired by
  [adaptive recovery](https://github.com/Neroued/ninfer/commit/ba3e4163), adapted to our controller.
- [x] Adapt the upstream Qwen4 evaluation suite to C=1/2, 16K output, 32K-96K MRCR inputs.
- [ ] Benchmark RAM versus ram-hot/disk at fixed quantization, 1/2 concurrency, 1K/8K/32K/96K
  prompts, 512 output tokens; capture process RAM, VRAM, TTFT, p50/p95 step latency, tok/s and
  draft acceptance. Use fixed seeds; warm and cold runs separately.
- [x] Review [NF4 CPU pipeline](https://github.com/Neroued/ninfer/commit/5e183802).
  Our current table format is not Neroued NF4; do not reinterpret IQ4_NL as NF4.
  Deferred as a format-compatibility project, not a speed patch for current IQ4_NL artifacts.
  If NF4 artifacts are supported, add format dispatch, scalar oracle, AVX2/AVX512 runtime
  detection (MSVC and GCC/Clang), invalid-scale tests, and measure PCIe overhead.
- [x] Adapt [cache reclaim](https://github.com/Neroued/ninfer/commit/50894343)
  to the independent image store: recover cold cached pages after a refused host pin, protect
  the file being restored, and do not touch live sequence state. Native CUDA host-cache tests
  cover logical and physical pressure. Full model mixed-concurrency stress is still pending.
- [x] Adapt [packed context capacity](https://github.com/Neroued/ninfer/commit/896d268f)
  principles to our existing actual-page capacity curves: bound candidates before addition,
  reject extra ranks below headroom even on fixed curves, avoid overflow in cache budgeting.
  Native capacity regression tests pass. No change to explicit headroom/calibration defaults.

## Phase 2: SM89 performance

- [ ] [GDN register recurrence](https://github.com/Neroued/ninfer/commit/65676ce0):
  compare existing fused control path, implement only missing Ada-compatible logic.
- [ ] [Fused execution](https://github.com/Neroued/ninfer/commit/b6d18d47):
  measure HC/GDN/PLE/QSA kernel launch and memory costs before porting; preserve numerical oracle.
- [x] QSA single-token append fusion: one CUDA graph node instead of two; existing FP64
  oracle and graph replay test passed on SM89.
- [ ] [Sparse QSA block-union](https://github.com/Neroued/ninfer/commit/2d1eba3c):
  additional Ada block-union/split routes require a separate algorithm port and benchmarks.
- [ ] [Vocabulary sampling](https://github.com/Neroued/ninfer/commit/afeab9fc9):
  profile scratch use and top-k, retain greedy/token acceptance and seeded sampling contracts.
- [ ] Benchmark DSpark/DFlash2/MTP against unchanged baseline on each applicable model.
- [x] Avoid native NVFP4/TMA/SM120-only code on SM89. No architecture-specific code imported.

## Measured CPU PLE gather

Ryzen 9 9950X3D, Windows, MSVC 18 toolchain, /O2, synthetic 72 MiB
IQ4_NL-sized table (1,048,576 x 72-byte rows). Fixed random rows, 50,000 iterations
for small batches and 256 for 16,384 rows; one warmup plus five measured trials,
median per process. Two alternating baseline/optimized runs; same checksums.

| Rows | Baseline us/batch | Optimized us/batch | Mean latency reduction |
| --- | --- | --- | --- |
| 16 | 0.118238 / 0.116848 | 0.080526 / 0.084982 | 29.6% |
| 32 | 0.173994 / 0.173676 | 0.118888 / 0.125072 | 29.8% |
| 128 | 0.594794 / 0.557536 | 0.409092 / 0.425554 | 27.6% |
| 16384 | 263.221 / 266.707 | 181.985 / 179.865 | 31.7% |

These are CPU row-gather timings, **not** end-to-end inference speedups.
Build the opt-in target `ninfer_ngram_ram_gather_probe` with benchmarks enabled,
or reproduce with `bench/models/qwen4_exp/ngram_ram_gather.cpp` linked to
`ngram_table.cpp`, `read_pool.cpp`, and `file_read_queue.cpp`, include
`src` and `include`, build with C++20 and optimizations. Compare baseline and
changed ngram_table.cpp with the same compiler, using an identical 75,497,472-byte
file (e.g. Python `bytes(range(256)) * (72 * 4096)`).

## Measured QSA single-token append

RTX 4090, Windows, CUDA 13.4, sm_89. Two alternating before/after runs, each
capturing 256 append calls in one graph; ten warmups and 33 timed replays.
The existing FP64 oracle and changed-position graph replay suite passed.

| Position mod 4 | Baseline median us | Fused median us | CUDA nodes |
| --- | --- | --- | --- |
| 0 | 1.7960 / 1.6440 | 0.8600 / 0.8600 | 2 -> 1 |
| 1 | 1.7960 / 1.6436 | 0.8600 / 0.8600 | 2 -> 1 |
| 2 | 1.7960 / 1.6439 | 0.8600 / 0.8600 | 2 -> 1 |
| 3 | 2.5960 / 2.3753 | 1.6600 / 1.6626 | 2 -> 1 |

A single append either retains a raw key or completes a pooled block, never
both. Multi-token prefill/verification retains the existing two-kernel order
to avoid overwriting keys before a pooling CTA reads them.
Build the opt-in target `ninfer_qsa_append_probe` with benchmarks enabled,
or reproduce with `bench/models/qwen4_exp/qsa_append_graph.cpp` linked to the
SM89 ops and core libraries. These are isolated append times, not model tok/s.

## Evaluation

Use `eval/configs/qwen4_35b_a3b_rtx4090.yaml` on a local OpenAI-compatible endpoint at
port 8080 with model ID `qwen4-35b-a3b`. Configure server concurrency at least as large as
the selected suite's target, output at least 16384, and context at least input + output +
chat framing; for the 96K-input long suite use 128K context **only if** measured capacity
allows it. Start smaller on 24 GB, choose an appropriate quantization and RAM residency.
Run vision separately with vision components enabled. These are evaluation limits, not
claims that a model fits or achieves Neroued's 5090 scores. Use the existing evaluation
CLI and compare the same suite, sampling, artifact and hardware before and after each port.

Release gates: native CPU tests, CUDA 12.9 and 13.4 SM89 CI, Windows/Linux artifacts,
runtime correctness and actual GPU A/B. Do not mix speculative performance changes into
a stable release before validation.
