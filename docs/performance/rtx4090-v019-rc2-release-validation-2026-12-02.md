# RTX 4090 v0.1.9 RC2 release validation

Date: 2026-12-02. Tested source: `79397225e76ed97c31b220602d687e4cdc245e1d`.
Windows, RTX 4090 (SM89), CUDA 13.4.92, Ryzen 9 9950X3D, 64 GB RAM.
These measurements qualify the frozen RC2, not arbitrary future commits or all model families.

## Build and tests

- Clean Release CUDA/C++ build: 1,848/1,848 steps, exit 0.
- Native CTest: 440 recorded, 384 passed, 56 skipped, zero failures or infrastructure errors. Skips are not passes. Gemma4 kernels and the full softmax attention test both passed.
- Python: 634 passed / 1 skipped (CI suites), 25 passed / 6 skipped (Windows lifecycle, plus 8 passing subtests), 92 passed (benchmark tooling); zero failures across these selected suites.
- Windows release PowerShell scripts and hosted release workflow/composite action syntax validated.
- Portable archive: 784,285,648 bytes, SHA256 `2046b9ac66dcb7d6c044211c14386287918eafdf9af4f3260a594c9db1c85114`. All 68 payload hashes verified after extraction; six programs' version checks passed with a restricted PATH.

## Real-model validation and limitations

19 additional real-model cases initially returned 16 passes, 2 failures and 1 skip. The two failures and the skip were investigated, not silently counted as passes.

- Huihui Qwen GSQ-RCO IQ3S Vision DFlash2: DFlash2, scoring, logprobs, stop strings, exact prefix restore, draft-off, persistence, pressure replay passed. Shared-prefill with `NINFER_EXPERIMENTAL_SHARED_PREFILL_ARITHMETIC=1` passed RK8V4 and RK4V4. Without the opt-in flag, RK8V4 produced the same eight diagnostic rows as the pre-sync baseline (maximum log probability change 0.869694; first token 9175 vs 9405). With the opt-in, all four maximum changes were zero. Keep the experiment off by default; this pre-existing limitation is not resolved for all configurations.
- Inkling 2: LoopCD with DSpark/DFlash2, shared prompts, wide decode, loop KV, Rank-1 shared prompts passed. Prompt-span with automatic expert cache failed to activate spans (512-token step, 512-token chunk). Explicit `NINFER_SPAN_CACHE_MIB=512` enabled a 4096-token step and passed both cases, with equal logits and following decode. Copied data: 10,506 vs 31,704 MiB (1,573 tokens), 9,912 vs 18,667 MiB (1,029 tokens). The automatic cache can disable spans when they would not help; this was a fixture/configuration issue.
- Qwen loading initially skipped because the test requires an explicit `--artifact`. With `--artifact <Huihui artifact> --speculative dflash2 --vision`, the original test failed on a contiguous-parent assumption. A standalone diagnostic using the same build libraries and the execution-compatible separate gate/up and context key/value preparation passed: 1,229 resident parents, 14,277,813,248 device bytes, vocabulary 248,077. The corresponding test-only correction is included with this report; the checked-in test must be rerun on the final source.
- Earlier numerical investigations found DFlash2 greedy divergence across execution routes and Inkling cross-build drift on one fixture. See the existing divergence and Inkling quality reports. The finite tests here do not establish numerical equivalence in every configuration or certify every supported model. No multi-hour soak was performed, by user request.

## Context boundary validation

Actual extracted RC2 package vs installed v0.1.8 and official WaveCut 2026-12-01.4 (7c55530). Same launcher/model configuration, K7 DFlash2, N24 n-gram, RK8V4, FP16 GDN, C1, prefill 4096, context 196608, 24 GiB host cache. Isolated journals/ports. One uncached synthetic raw-token request per size and build; each generated 1024 tokens. Exact output-token hashes matched all three builds at all four sizes.

| Input tokens | RC2 seconds | v0.1.8 seconds | WaveCut seconds |
| ---: | ---: | ---: | ---: |
| 32768 | 10.834 | 10.160 | 11.474 |
| 65536 | 21.430 | 21.083 | 23.268 |
| 131072 | 52.766 | 51.071 | 52.621 |
| 195584 | 82.624 | 86.755 | 88.584 |

At the full 196608-token budget, RC2 wall time was 4.76% lower than v0.1.8 and 6.73% lower than WaveCut. Shorter contexts were slower than v0.1.8 in this single sample; the 32K and 128K measurements exceed a 2% regression threshold. Do not treat these non-repeated synthetic measurements as a proven speedup or a general no-regression result.

## Short actual Qwen Code replay

Five matched, counterbalanced three-arm groups, three tasks per session, 15 sessions and 45 scored tasks. Qwen Code 0.25.3, isolated runtime, same read-only fixture and settings, xhigh, forced compaction; no production MCPs. Every session completed six streaming requests, one read_file call and two compactions. 90 successful requests and 30 compactions; no reported request errors. Maximum prompt approximately 32.7K, not a 196K agent workload.

| Metric (session median unless total) | RC2 | v0.1.8 | WaveCut |
| --- | ---: | ---: | ---: |
| Correct tasks (total) | 15/15 | 15/15 | 13/15 |
| Wall seconds | 46.516 | 48.276 | 48.436 |
| Server seconds | 42.558 | 44.641 | 44.826 |
| Prefill tokens/s | 3597.53 | 3594.94 | 3558.26 |
| Decode tokens/s | 270.58 | 282.11 | 264.27 |
| Output tokens | 4475 | 5345 | 4657 |

RC2 median wall time: -3.65% vs v0.1.8, -3.96% vs WaveCut. RC2 beat each comparator in four of five matched groups; paired RC2/WaveCut wall changes: -8.42%, -6.79%, +3.16%, -31.38%, -2.96%. RC2/stable: -6.22%, -36.63%, -1.90%, -32.72%, +1.05%. The large reference outliers and correlated two incorrect answers in a single WaveCut session warrant caution. All RC2 and stable task answers matched each other. This short synthetic replay supports compatibility and task completion, not a universal quality or speed claim; the 5% repeatable end-to-end optimization target is not established by the median comparison. Retain the current launcher settings; do not merge unrelated experiments.

## Release requirements

Before publishing a stable tag, confirm the final merged source differs from the frozen tested runtime only in tests/documentation, rebuild with the final version and revision, rerun the corrected loading test and focused regression checks, package and verify hashes, and run a real-model smoke test from the extracted final archive. Report the skips, known shared-prefill limitation, numerical findings and lack of long-duration testing. Do not promote the RC2 archive under a different version label.
