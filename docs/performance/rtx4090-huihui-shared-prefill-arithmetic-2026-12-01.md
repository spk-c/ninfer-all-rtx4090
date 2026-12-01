# RTX 4090 Huihui: scoped shared-prefill arithmetic experiment

2026-12-01; native Windows/WDDM, RTX 4090 SM89, candidate libraries a6854c9d9, Huihui Qwen3.8 27B GSQ-RCO IQ3S Vision DFlash2. Follow-up to [operation-width isolation](rtx4090-huihui-shared-prefill-diagnosis-2026-12-01.md). [Validated machine-readable evidence](rtx4090-huihui-shared-prefill-arithmetic-2026-12-01.json).

## Root-cause localization

Same actual-artifact hybrid read fixture, FP16 GDN, four independently cached suffixes of 24/25/27/43 columns (packed 119), 383 reused tokens each. Separate instrumented executables captured the actual tensor intermediates with synchronous copies (not performance runs). All first-layer input and standalone-versus-segment reference comparisons matched exactly. GDN input, normalized hidden, QKV, z and post-convolution Q/K/V were identical. The earliest differing tensors were the FP32 control values: g and beta each differed in 3648 of 5712 values; max absolute differences 0.00206518 and 0.000768006 respectively. The dense 27B fused norm/control SIMT route applies through 42 columns; larger calls compose RMSNorm and MMA control projections. Keeping the per-segment control arithmetic alone reproduces the complete GDN-split fixture results; the large QKV and output products can remain packed.

With control arithmetic matched, first FFN divergence across all 64 layers was layer 13 (layers 0–12 outputs and layer 13 input exactly equal). That layer uses IQ1_M gate weights (separate up) and IQ3_XXS down weights. Its normalized hidden matched, but 1424299/2071552 SwiGLU activation elements and 302954/609280 residual elements differed. IQ1_M has no dense integer MMQ route here. Existing GGUF fallback uses chunks of quantized vector products through 64 columns, then dequantizes for a cuBLAS product above that threshold. Forcing only the IQ1_M vector fallback at the small packed width, along with per-segment GDN control, eliminated all four readout differences in RK8V4 and RK4V4. This identifies the relevant dispatch changes for the reproduced fixture, not an independent higher-precision accuracy oracle or a universal kernel defect.

## Prototype latency

One independently linked prototype executable, three fresh processes per arm, order baseline/target/split, split/target/baseline, target/baseline/split. Timing covers group submission through all four handle completions after the fixture's warmup; no synchronous intermediate tracer active. All arms retain the original one-pass/four-request and numeric assertions. Target = GDN control-only split + small IQ1_M vector route; split = whole GDN and FFN per segment. The baseline intentionally fails the original numeric test; the two reference-compatible variants pass on every start.

| Arm | Group wall times, ms | Median, ms | Max readout delta |
| --- | --- | ---: | ---: |
| Baseline | 56.8759 / 59.3855 / 61.5037 | 59.3855 | 0.869694 |
| Target | 58.3300 / 62.7535 / 59.7511 | 59.7511 | 0 |
| Full GDN/FFN split | 113.583 / 117.754 / 113.432 | 113.583 | 0 |

Target median +0.62% vs baseline, -47.39% vs full split. This is a tiny four-read fixture with three samples, not a general speedup claim. The final scoped implementation below was built and validated separately.

## Scoped experimental implementation

NINFER_EXPERIMENTAL_SHARED_PREFILL_ARITHMETIC=1 opts in. Default is unchanged. The guard is in Qwen TextContext::prefill_final_batch: dense 5120-hidden / 48-value-head GDN geometry, no steering or loop/column-row adapters, 2–4 sample-producing independent text segments, 9–64 columns each, total 65–256 columns. Existing batch entry guards reject split execution and media/unsupported paths. Only in that scoped host-thread dispatch context, split the small GDN norm/control calculation and use IQ1_M quantized vector fallback rather than dequantized GEMM. All other products and packed attention/head remain unchanged. The scope restores its prior value at exit, including exceptions; normal single-lane and long prefills do not opt in. Scope does not alter model artifacts, KV formats, test tolerances, or production settings.

Compiled the two changed C++ translation units against the existing native candidate libraries using the native standalone hybrid test linkage; the new scope header is included by both units. Final dense guard was rebuilt and retested.

| Final scoped validation | Result |
| --- | --- |
| Enabled RK8V4 shared-prefill (FP16 GDN) | PASS, delta 0, group 61.1686 ms |
| Enabled RK4V4 shared-prefill (FP16 GDN) | PASS, delta 0, group 59.3231 ms |
| Enabled RK8V4 restore-exact-dflash2 | PASS |
| Enabled RK8V4 drafting-off-dflash2 | PASS |
| Enabled RK8V4 persist-dflash2 | PASS |
| Unset option, RK8V4 shared-prefill | Expected original FAIL, same four numeric rows |

The persist test passed assertions but also logged an abandoned final shutdown cache save, as earlier. Initial diagnostic compile errors were corrected before measurements; trace instrumentation and global diagnostic overrides are not part of this implementation. The report's prototype timing is not a repeated benchmark of the final scoped executable. No full portable rebuild/package or cross-device qualification in this round.

Raw traces and build/test scripts stay local in C:/coding/ninfer-codex-deps/roadmap-shared-intermediates, roadmap-shared-ffn-layers, roadmap-shared-ffn13, roadmap-shared-control-probe, roadmap-shared-iq1m-probe, roadmap-shared-timed-probe and roadmap-shared-scoped. The JSON contains reduced numeric evidence and hashes, not raw tensors.

## Disposition

Keep the option experimental and off. Need dedicated boundary/mixed-width, cancellation/exception, broader model/GPU and long-session validation, normal build/CTest/package qualification, and independent numerical oracle before proposing a default. The current production C1 profile does not use this multi-lane path. DFlash2 greedy divergence and Inkling cross-build differences are separate unresolved gates. No production deployment or release; PR #74 remains draft.
