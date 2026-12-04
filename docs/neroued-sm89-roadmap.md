# Neroued backports for RTX 4090 (SM89)

Baseline: Wavecut `fe59ac4e`, RTX 4090 `8c4b4328`, Neroued `85ccbb83` (2026-12-04).
Neroued targets SM120a/SM121a and has diverged from our runtime. Port contracts and
measured improvements, not entire commits. Preserve Windows and Linux, CUDA 12.9/13.4,
GGUF/IQ and legacy v3 artifacts.

## Follow-up sync: Neroued cbe31803

Wavecut `083884f5` is merged, including the upstream RTX PRO 6000 Qwen4
1M-context measurements (not RTX 4090 measurements).

[Original context CPU optimization](https://github.com/Neroued/ninfer/commit/cbe31803add9fce93f6caab99389356713a5ba00):
adapt the repeated victim-selection improvement to our independent image store.
Build a single LRU heap for each reclaim operation (O(n + k log n) victim
selection for k victims, instead of O(n*k)), retain original tie-breaking,
and compact the image vector only once after logical reclaim. Apply the same
heap selection to physical host pressure and disk-budget eviction. Keep the
requested disk image protected throughout logical room-making as well as
physical pin recovery. Multiple separate disk spills can still require
separate disk heaps; no claim that the entire reclaim path is linear.

Native Windows/CUDA host-cache tests pass, including multiple victims,
physical pressure, and logical disk restore/export with only one disk image
fitting. Neroued's history-directory, recovery scoring, session planner and
reclaim-selection changes target a different runtime contract and are not
directly imported. Their RTX 5090 latency measurements do not establish
speedups for our store. Full-model long-context benchmarking remains pending.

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

- [x] Screen [GDN register recurrence](https://github.com/Neroued/ninfer/commit/65676ce0):
  reviewed: current recurrent.cuh already keeps decode state in registers; Neroued's
  remaining chunked recurrence rewrite has different layout/precision contracts and
  is not a drop-in Ada optimization. Interleaving independent register reductions was
  bit-identical in the recurrent A/B probe but did not improve latency; rejected.
  Separate chunked-prefill port and qualification remain deferred.
- [x] Screen [Fused execution](https://github.com/Neroued/ninfer/commit/b6d18d47):
  existing HC write/read and GDN conv/control fusion already cover the corresponding paths.
  The HC fusion was measured at Qwen4-A3B geometry on SM89; PLE/QSA measurements above
  qualify targeted changes. Further fused projection or Blackwell-only routes remain deferred.
- [x] QSA single-token append fusion: one CUDA graph node instead of two; existing FP64
  oracle and graph replay test passed on SM89.
- [ ] Deferred [Sparse QSA block-union](https://github.com/Neroued/ninfer/commit/2d1eba3c):
  the upstream implementation is RTX5090-specific. Additional Ada block-union/split
  routes require a separate algorithm port, numerical tests and benchmarks; not imported.
- [x] [Vocabulary sampling](https://github.com/Neroued/ninfer/commit/afeab9fc9):
  reuse the speculative compact BF16 partial selector for unpenalized ordinary sampling
  at caps 2-20, use a reduction instead of a sort at cap 1, retain the original large-cap
  and adjusted-logit routes. Full BF16/FP32 sampling oracle passed on SM89. The upstream
  cross-model vocabulary API rewrite and workspace redesign remain outside this patch.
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

## Measured ordinary vocabulary sampling

RTX 4090, Windows, CUDA 13.4, sm_89; BF16 logits with 248077 vocabulary
entries (physical stride 248320), temperature 0.6, no penalties. Fixed random
inputs and seeds. Each graph contains 32 sample calls, ten warmups and 33
timed replays. Values below are medians from two alternating A/B runs
(microseconds per sample call). Returned token IDs were identical.

| Batch | Top-k | Baseline us | Optimized us |
| --- | --- | --- | --- |
| 1 | 1 | 10.112 / 9.309 | 4.704 / 4.732 |
| 2 | 1 | 14.907 / 13.664 | 5.472 / 5.495 |
| 8 | 1 | 38.528 / 38.496 | 9.342 / 9.280 |
| 1 | 20 | 15.104 / 13.823 | 13.312 / 13.344 |
| 2 | 20 | 18.240 / 18.334 | 17.214 / 17.152 |
| 8 | 20 | 43.584 / 43.776 | 31.744 / 31.742 |
| 1 | 64 | 26.463 / 24.160 | 24.118 / 24.192 |
| 2 | 64 | 28.576 / 28.576 | 28.573 / 28.672 |
| 8 | 64 | 54.617 / 54.688 | 54.650 / 54.523 |

The compact selector was slower at cap 64 in the initial screen, so that
route still uses the original full sort. Small-cap measurements are not
end-to-end model speedups. The test includes BF16/FP32 numerical oracles,
masks, token counts and stochastic draws. Reproduce via the opt-in target
`ninfer_sampling_graph_probe`. No change to speculative acceptance contracts.

## GDN and HC architecture screening

The GDN candidate interleaved four independent FP32 warp reductions before updating
the same register-resident state. On the RTX 4090, both FP16 and FP32 state storage,
T=1/4/8/16, Hqk=16 and Hv=32, matched the baseline output/state byte hashes in all
eight cases. Two alternating runs (32 calls per graph, 10 warmups and 33 samples)
found no repeatable speedup: for example FP16 T=1 was 1.952/1.792 us before and
1.974/1.814 us after; FP32 T=8 was 7.136/6.487 us before and 7.104/6.464 us after.
The production GDN candidate was reverted. The internal-route baseline probe
`ninfer_gdn_recurrent_graph_probe` remains available for future experiments.

The existing HC write/read fusion was measured with the Qwen4-35B-A3B geometry
(hidden 2048, low rank 256, four streams) on SM89, CUDA 13.4. The BF16-input path
was compared with the separate public Ops (cold L2, 61 rotated samples).

| T | Separate median us | Existing fused median us | Graph nodes |
| --- | --- | --- | --- |
| 1 | 13.312 | 11.264 | 4 -> 3 |
| 4 | 18.432 | 16.384 | 4 -> 3 |
| 8 | 29.696 | 28.672 | 4 -> 3 |
| 16 | 32.768 | 26.624 | 10 -> 9 |

The fusion already exists in Wavecut and is not a new speedup attributable to this PR.
Run the existing HC benchmark with `--qwen4-a3b` to reproduce. No new HC or GDN
production kernel is included on the strength of these measurements.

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
