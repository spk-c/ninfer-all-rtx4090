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
- [x] Adapt the upstream Qwen4 evaluation suite to C=1/2, 16K output, 32K?96K MRCR inputs.
- [ ] Benchmark RAM versus ram-hot/disk at fixed quantization, 1/2 concurrency, 1K/8K/32K/96K
  prompts, 512 output tokens; capture process RAM, VRAM, TTFT, p50/p95 step latency, tok/s and
  draft acceptance. Use fixed seeds; warm and cold runs separately.
- [ ] Review [NF4 CPU pipeline](https://github.com/Neroued/ninfer/commit/5e183802).
  Our current table format is not Neroued NF4; do not reinterpret IQ4_NL as NF4.
  If NF4 artifacts are supported, add format dispatch, scalar oracle, AVX2 and AVX512
  runtime detection (MSVC and GCC/Clang), invalid-scale tests, and measure PCIe overhead.
- [ ] Adapt [cache reclaim](https://github.com/Neroued/ninfer/commit/50894343)
  to our independent context store/scheduler; ensure no active or paused request loses state.
- [ ] Adapt [packed context capacity](https://github.com/Neroued/ninfer/commit/896d268f)
  to actual allocator classes; portable overflow-safe arithmetic without GNU-only int128.
  Keep explicit 4090 headroom and existing calibration defaults; validate with mixed C=1/2 requests.

## Phase 2: SM89 performance

- [ ] [GDN register recurrence](https://github.com/Neroued/ninfer/commit/65676ce0):
  compare existing fused control path, implement only missing Ada-compatible logic.
- [ ] [Fused execution](https://github.com/Neroued/ninfer/commit/b6d18d47):
  measure HC/GDN/PLE/QSA kernel launch and memory costs before porting; preserve numerical oracle.
- [ ] [Sparse QSA](https://github.com/Neroued/ninfer/commit/2d1eba3c):
  implement and test Ada block-union/split routes, including long-context, short batches and fallback.
- [ ] [Vocabulary sampling](https://github.com/Neroued/ninfer/commit/afeab9fc9):
  profile scratch use and top-k, retain greedy/token acceptance and seeded sampling contracts.
- [ ] Benchmark DSpark/DFlash2/MTP against unchanged baseline on each applicable model.
- [ ] Avoid native NVFP4/TMA/SM120-only code on SM89. Review each architecture guard.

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
