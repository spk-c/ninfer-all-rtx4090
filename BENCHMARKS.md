# NInfer RTX 4090 benchmarks


## Current measured GPU-resident profile — v0.1.20

**RTX 4090 unlocked, Ryzen 9 9950X3D, 64 GiB DDR5-6000, Windows CUDA 13.4, 450 W.**
Heretic V2 UD-IQ4_XS MTP1207 Q5_K + Q8_0 Engram, DFlash2 K6/0.6,
GPU experts, INT8 KV, 204,800 context, chunk 4096, context lookup 8/7,
Vision overlay 512, XHigh default; three-switch SM89 profile plus selective KV staging.

| Actual input tokens | Prefill (tok/s) | Decode (tok/s) |
| ---: | ---: | ---: |
| 16,384 | 8,817.0 | 389.1 |
| 65,536 | 9,702.8 | 657.5 |
| 131,072 | 9,185.5 | 296.1 |
| 200,000 | 8,669.8 | 531.3 |

Exact published Windows archive, three cold measurements per cell, greedy
256-token output, thinking off. Decode includes context lookup and is
prompt-dependent. All five feature checks passed, including 204,800 positions.
Q8_0 vs IQ4_NL coding: 140/187 vs 130/187 functional cases, 13/18 vs 14/18
fully solved Python tasks; both 3/3 C++ edits. Mixed quality result,
not a proven Q8_0 advantage. Runtime startup free VRAM was only 52.7 MiB;
this is an opt-in high-throughput profile, not a general default.

**[Full setup, hardware, and measurements](docs/performance/rtx4090-v020-qwen4-q8-device-2026-12-08.md)** ·
[INI profile](configs/rtx4090-qwen4-iq4xs-mtp1207-q8-device-v020.ini) · [Numeric evidence](docs/performance/rtx4090-v020-qwen4-q8-device-2026-12-08.json).

## v0.1.16 - exact archive, near-1M input

16/16 completed cells passed on Windows CUDA 13.4 using the published archives; the candidate archive was SHA-256 verified before extraction. Hardware: RTX 4090 24 GB, Ryzen 9 9950X3D, 64 GB RAM. Both Heretic V2 models use their matching shared IQ4_NL Engram in RAM, device experts, INT8 KV, 1024-token prefill, greedy seed 42, no thinking, CUDA graphs and context lookup 8/7. Each cell generates 256 tokens.

### Heretic V2 UD-IQ4_XS: v0.1.15 vs v0.1.16

| Actual input | Draft | v0.1.15 decode | v0.1.16 decode | Change |
| ---: | --- | ---: | ---: | ---: |
| 8,000 | DFLASH2 K6 | 257.7 | 276.5 | +7.30% |
| 8,000 | MTP K3 | 280.4 | 283.5 | +1.11% |
| 200,000 | DFLASH2 K6 | 246.2 | 238.8 | -3.01% |
| 200,000 | MTP K3 | 250.0 | 250.2 | +0.08% |

### Heretic V2 UD-IQ3_S: v0.1.16 long-context screen

| Actual input | Context limit | MTP K3 prefill | DFlash2 K6 prefill | MTP K3 decode | DFlash2 K6 decode |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 200,000 | 204,800 | 8,270 | 9,030 | 250.9 | 268.9 |
| 247,566 | 262,144 | 7,750 | 7,880 | 238.5 | 289.0 |
| 494,303 | 524,288 | 6,490 | 7,270 | 219.1 | 230.9 |
| 985,854 | 1,048,576 | 2,480 | 2,850 | 145.5 | 162.9 |

All rates are tokens/s. At 985,854 actual input tokens (1,048,576 configured positions), DFlash2 achieved 162.9 tok/s versus 145.5 for MTP (+11.96%); full process time 359.92 s versus 411.78 s. Startup free VRAM was 494.9 MiB versus 857.3 MiB. Both finished with zero fallback steps. Every same-model/same-prompt comparison has identical output SHA-256. The original remote wrapper hit its 600-second total limit; both 1M cases were successfully retried separately, not counted as failed inference.

**Scope:** single measurements, text-only CLI. Prompts above 200K concatenate existing corpus segments and may favor lookup; this is not a retrieval or coding-quality benchmark. No full 1,048,576-token input, Vision, API serving, GSQ-RCO, Linux GPU or CUDA 12.9 GPU test was performed. DFlash2 was 3.01% slower at 200K on IQ4_XS; no blanket speedup claim. All four native archives passed hosted build/packaging/checksum verification. Maintainer approved stable promotion on 2026-12-06.

[Machine-readable evidence (16 records)](https://github.com/spk-c/ninfer-all-rtx4090/blob/master/docs/performance/rtx4090-v016-long-context-2026-12-06.json) | [Native matrix](https://github.com/spk-c/ninfer-all-rtx4090/actions/runs/47642210713)


## Qwen4 Heretic V2 model evaluation

[Model card](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3) · [V2 evaluation](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/blob/main/EVALUATION.md) · [Historical V1 200K benchmark matrices](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/blob/main/BENCHMARKS-V1.md). Historical V1 decode (319.2 tok/s peak, 238.4 tok/s at 200K actual input) and development-runtime results must not be interpreted as V2 measurements.

[Latest release](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest) · [Interactive project benchmark pages](https://spk-c.github.io/ninfer-all-rtx4090/benchmarks.html) · [Methodology](docs/performance/methodology.md)

## Real-world agentic coding — DurableQueue (Qwen Code 0.29.4)

One RTX 4090, same Heretic V2 UD-IQ4_XS, DFlash2 K6 + context lookup 8/7, INT8 KV, 204,800 configured context, Vision off.

| Observed session metric | GPU-resident experts | Hybrid CPU/GPU |
| --- | ---: | ---: |
| Weighted decode | **334.65 tok/s** | 302.57 tok/s |
| Computed prefill | 6,414.77 tok/s | 6,825.70 tok/s |
| API-session elapsed | 11m 53s | 9m 54s |
| Generated tokens | 150,932 | 115,878 |
| Maximum actual prompt | 158,509 | 156,700 |
| Independently rerun self-authored tests | 142/142 | 138/138 |
| Engine recoveries | 0 | 0 |

**Case study, not controlled A/B:** one run per placement, unequal generated work; persistent Qwen Code memory was enabled and the second run recognized the first task. Independent audit found defects in both implementations. Local development build `95ff7f846`, not the released archive. Both used lookup; no lookup-off agent comparison.

[Full case study, task, limitations and independent audit](docs/performance/rtx4090-qwen4-durablequeue-2026-12-05.md) · [226 sanitized request records](docs/performance/rtx4090-qwen4-durablequeue-2026-12-05.json).

## December 2026: v0.1.10 roadmap and release evidence

The following measurements were recorded on an RTX 4090 (24 GB) with the pinned Huihui Qwen3.8 27B IQ3_S Vision DFlash2 artifact. Unless stated otherwise, the comparisons use development binaries, not the exact released v0.1.10 binary. The leading serving configuration is fixed 196,608-token context and physical KV capacity, 8 GiB host cache, RK8V4, FP16 GDN, DFlash2 K7, N-gram N24/min12, prefill 4096, concurrency 1. See the [complete roadmap report](docs/performance/rtx4090-qwen-upstream-roadmap-results-2026-12-02.md), [status and limitations](docs/performance/rtx4090-upstream-roadmap-status-2026-12-03.md) and [profile proposals](docs/performance/rtx4090-qwen-profile-proposals-2026-12-03.md).

### Agentic coding: repeated 900-second fixtures

| Pair | RC2 correct tasks | Roadmap candidate correct tasks | Common request wall-time change |
| --- | ---: | ---: | ---: |
| 1 | 217 | 220 | -1.391% |
| 2 | 215 | 215 | +0.441% |
| 3 | 215 | 216 | -0.203% |
| Median relative change | — | +0.465% | -0.203% |

All three pairs passed functionality and matched observed work counters, not exact token identity. The 5% throughput target was not met. These repeated warm fixtures are not a general coding benchmark or multi-hour project simulation. Five short actual Qwen CLI pairs also passed functionality, with varied wall times (including slower candidate runs). [Timed measurements](profiles/bench/rtx4090-qwen-v010-public-20261203/timed-agent.json) · [Qwen CLI measurements](profiles/bench/rtx4090-qwen-v010-public-20261203/qwen-cli.json).

The separate combined replay versus RC2 had three functional, matched-safe pairs and a median wall-time change of -0.192%. Versus Wavecut, all three pairs were functional but none matched work (host restore differences); the observed +0.535% median wall-time change is **not a valid comparative performance result**. [RC2 A/B](profiles/bench/rtx4090-qwen-v010-public-20261203/rc2-ab.json) · [Wavecut A/B](profiles/bench/rtx4090-qwen-v010-public-20261203/wavecut-ab.json).

### Engine prefill and decode screening

One measured repetition after one warm-up per cell; 512 timed decode tokens. The synthetic corpus is highly favorable to N-gram copying, so decode figures must not be interpreted as typical interactive generation.

| Prompt | Control prefill tok/s | Candidate prefill tok/s | Control decode tok/s | Candidate decode tok/s |
| --- | ---: | ---: | ---: | ---: |
| 32,768 | 3246.24 | 3297.95 | 560.39 | 634.59 |
| 131,072 | 2595.68 | 2609.96 | 467.25 | 482.44 |

[Engine measurement data](profiles/bench/rtx4090-qwen-v010-public-20261203/prefill-engine.json). This is a screening measurement, not an isolated kernel speedup or a claim about final-release throughput.

### Resource policies

| Host cache | Median paired wall-time change vs 24 GiB |
| --- | ---: |
| 8 GiB | -0.086% |
| 12 GiB | -0.075% |
| 24 GiB | Reference |

Three valid short rounds, no meaningful wall-time advantage for larger host caches. Keep 8 GiB for this profile. [Host-cache data](profiles/bench/rtx4090-qwen-v010-public-20261203/host-cache.json).

Prefill chunk 4096 passed the matched screen; 2048 had 0/3 matched rounds and +36.98% observed wall time; 8192 had no valid rounds. Do not treat the unmatched result as a controlled speed ratio. [Chunk data](profiles/bench/rtx4090-qwen-v010-public-20261203/prefill-chunk.json).

The committed adaptive-feedback change passed one matched old/new replay per policy: fixed -2.114%, adaptive -0.740% wall time. This is not a matched comparison of adaptive versus fixed; their workloads differ. Fixed K7 remains preferred. [Draft data](profiles/bench/rtx4090-qwen-v010-public-20261203/adaptive-draft.json).

### Exact v0.1.10 Windows archive: 196K context and mixed Vision

| Metric | Recorded value |
| --- | ---: |
| Configured context / physical KV | 196,608 tokens |
| Near-limit text prompt | 195,584 tokens |
| Generated output before and after images | 1,024 tokens each |
| Cold request | 84.578 s |
| Return request after three images | 6.797 s |
| Reused prompt | 188,416 tokens (96.34%) |
| Minimum sampled board-free VRAM | 1,588 MiB |

All three synthetic color images (512×512, 1920×1080, 3840×2160) returned the expected answer; cold/return output digests matched exactly. This is one candidate-only functional smoke test of the extracted published Windows CUDA 13.4 archive, not a general Vision quality or comparative speed benchmark. Separate development tests passed two more fixed-capacity runs; the automatic-capacity screen failed its reserve gate. [Release smoke data](profiles/bench/rtx4090-qwen-v010-public-20261203/vision-release.json) · [Development repeats](profiles/bench/rtx4090-qwen-v010-public-20261203/vision-development.json) · [Automatic-capacity screen](profiles/bench/rtx4090-qwen-v010-public-20261203/vision-auto-screen.json).

Release qualification: 384 native passes / 56 historical skips / 0 failures / 0 new skips, 983 CPU Python passes / 1 skip, 51 targeted Windows checks. Archive identity and real GPU smoke passed separately. The test-source revision differs from the release stamp; compiled source was unchanged as documented in the roadmap. The 24 failures from running Linux-specific tooling tests on Windows are not counted as Linux qualification. Linux and CUDA 12.9 compatibility assets are not GPU-qualified by these tests. [Qualification](profiles/bench/rtx4090-qwen-v010-public-20261203/release-qualification.json) · [440 native case records](profiles/bench/rtx4090-qwen-v010-public-20261203/native-cases.csv) · [24 structured-output checks](profiles/bench/rtx4090-qwen-v010-public-20261203/protocol-checks.json) (196K allocation, actual prompt at most 582 tokens).

### Downloadable numeric evidence

- [Machine-readable measurements CSV](profiles/bench/rtx4090-qwen-v010-public-20261203/measurements.csv)
- [Selected JSON evidence directory](profiles/bench/rtx4090-qwen-v010-public-20261203/)
- [Provenance and original evidence hashes](profiles/bench/rtx4090-qwen-v010-public-20261203/provenance.json)

These exports retain selected numeric observations, configuration, verdicts and artifact hashes. Private journals, absolute paths, prompt/response payloads, binaries and large profiler captures are intentionally not published. Missing values are not zeroes.

## Earlier benchmarks and reference data

| Topic | Report |
| --- | --- |
| Qwen IQ3_S / DFlash2 | [Serving and draft-width results](docs/performance/rtx4090-huihui-iq3s-dflash2.md), [December width sweep](docs/performance/rtx4090-huihui-draft-width-2026-12-01.md) |
| Agentic coding, long context | [Coding](docs/performance/rtx4090-v014-coding-2026-11-26.md), [Long context](docs/performance/rtx4090-v014-long-context-2026-11-26.md) |
| Inkling / Bonsai | [Quality and Bonsai](docs/performance/rtx4090-inkling-quality-and-bonsai-2026-12-01.md), [Inkling draft tests](docs/performance/rtx4090-inkling-long-drafts-2026-12-01.md), [Bonsai and draft width](docs/performance/rtx4090-v014-bonsai-and-draft-2026-11-26.md) |
| Wavecut comparisons | [Agent replay](docs/performance/rtx4090-wavecut-7c555300-agent-replay-2026-12-01.md), [Earlier replay](docs/performance/rtx4090-wavecut-agentic-replay.md) |
| CUDA graphs / memory | [Graph screening](docs/performance/rtx4090-graph-screening-2026-11-28.md), [Context calibration](docs/performance/rtx4090-context-calibration-2026-11-25.md) |
| N-gram / IQ3 / prefill | [N-gram archive](docs/performance/rtx4090-huihui-ngram-archive-2026-12-01.md), [Activation screening](docs/performance/rtx4090-huihui-iq3-activation-2026-12-01.md), [Shared prefill](docs/performance/rtx4090-huihui-shared-prefill-arithmetic-2026-12-01.md) |
| GGUF / stability | [GGUF](docs/performance/rtx4090-gguf-2026-10.md), [Stability matrix](docs/performance/rtx4090-stability-2026-10.md) |
| llama.cpp | [Pilot comparison and limitations](docs/performance/rtx4090-v014-llama-cpp-pilot-2026-11-26.md) |

[All performance reports](docs/performance/) · [Historical raw benchmark files](profiles/bench/) · [Model cards](https://huggingface.co/SPK1337). Historical data remains attached to its original revision and configuration. No new benchmark runs were performed for this publication.
