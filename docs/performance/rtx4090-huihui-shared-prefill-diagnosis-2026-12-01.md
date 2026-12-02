# RTX 4090 Huihui: shared-prefill operation-width diagnosis

2026-12-01; native Windows/WDDM, RTX 4090 SM89; candidate runtime a6854c9d9. Follow-up to [RK8V4 cache qualification](rtx4090-huihui-rk8v4-isolation-2026-12-01.md). [Validated JSON](rtx4090-huihui-shared-prefill-diagnosis-2026-12-01.json). All model tests used the same Huihui Qwen3.8 27B GSQ-RCO IQ3S Vision DFlash2 artifact, hybrid real-test fixture and unchanged assertions (logprob tolerance 0.26). The production launcher, binary, and original runtime source remain unchanged.

## Operation isolation

The original RK8V4/FP16 GDN shared-prefill fixture fails, selecting token 9175 rather than the standalone token 9405 in read 0. All four requests reuse 383 tokens, and the reported max logprob difference is 0.869694. Previous control-build comparison reproduced the same values. Six existing route-override trial runs did not pass; they are exploratory only (the PowerShell environment cleanup was not independently verified for every arm).

Independently compiled a replacement text.cpp object, linking the original native libraries and hybrid test object without replacing any installed binaries. Scalar output-head projections alone reproduce all four baseline values exactly. Executing each full segment separately through the layers yields zero measured differences, so the diagnostic was narrowed to per-operation width. The first stage-split diagnostic erroneously nested ScopedPositions/ScopedEnvelope, which clear rather than restore their pointers; invalid runs were excluded. The corrected diagnostic uses ScopedValue to restore all bindings and tests every nonempty combination of GDN (g), Attention (a), and FFN (f) segment-local execution, with scalar head in that screen:

| Split operations | Max logprob delta | Test |
| --- | ---: | --- |
| g | 0.645422 | FAIL |
| a | 0.869694 | FAIL |
| f | 0.824669 | FAIL |
| ga | 0.645422 | FAIL |
| gf | 0 | PASS |
| af | 0.824669 | FAIL |
| gaf | 0 | PASS |

Then removed the scalar-head change and reran gf with the original packed head: RK8V4 and RK4V4 both passed, with all four selected IDs 9405/2083/32/19, 383 reused tokens each and zero measured logprob differences. No assertion or tolerance changes. This is a useful reference execution path, not an optimized fix: splitting GDN and FFN may reduce batching throughput, and no throughput measurements, broad branch/steering/adapter tests or independent numerical oracle qualify it for default use. The exact arithmetic operation responsible remains unidentified. Attention splitting is not required in this fixture. Do not infer universal cache correctness from these four reads.

## Direct MMQ width screen

New standalone CUDA probe reuses the established packed-weight generator, deterministic BF16 input/residual, 119 columns versus the same 29-column slice at offset 31, 17408x5120 and 5120x17408, Q4_K/IQ2_S/IQ3_XXS/IQ3_S/IQ4_XS. Both FP32 matrix output and BF16 accumulate epilogue compared. Ten cases, 3266560 values per epilogue, all finite and exactly equal; zero relative L2 and maximum absolute difference. This excludes those specific matrix-width cases as an immediate reproducer, not all MMQ shapes, fused operations or model-weight distributions. No independent FP64 oracle. The probe is diagnostic and reports counts/errors; the validating reducer checked equality. Source: bench/ops/gguf_mmq_width_probe.cu. Compiled with the existing CUDA 13.4.92 SM89 MMQ store test command (remove bundled-main and dependency-output flags, substitute source/object), linked with the existing standalone real-test link command and matching candidate libraries.

## Reproduce the reference path

The patch tools/bench/qwen_shared_prefill_split_diagnostic.patch is **not applied to the runtime**. In an isolated checkout of this sync revision, verify with git apply --check, apply the patch there, build the native hybrid real-test target, and set:
- NINFER_TEST_ARTIFACT=<local Huihui artifact>
- NINFER_HYBRID_KV_DTYPE=rk8v4 (or rk4v4)
- NINFER_HYBRID_GDN_FP16=1
- NINFER_HYBRID_REAL_SCENARIO=shared-prefill
- ROADMAP_SPLIT_STAGE=gf

Unset ROADMAP_SPLIT_STAGE for baseline behavior. The diagnostic is only qualified for this single-rank, no-steering fixture. Do not install the patched runtime or use it as an optimization. Raw local data and separately linked executables: C:/coding/ninfer-codex-deps/roadmap-shared-stage-probe, roadmap-shared-gf-probe, roadmap-shared-segments-probe, roadmap-shared-head-probe, roadmap-mmq-width-probe, roadmap-shared-route-screen.

## Disposition

Release gate remains open: the reference path localizes the divergence to width-dependent GDN/FFN execution, but does not establish a performance-preserving kernel fix. Next isolate individual intermediates (norm/control/QKV, recurrence/output, gate/up/SwiGLU/down and fused residual paths) against the reference, then independent numerical validation and performance qualification. Wider release failures, DFlash2 greedy divergence and Inkling cross-build differences remain outstanding. Keep both drafts and stable production unchanged.
