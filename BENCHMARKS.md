# NInfer RTX 4090 benchmarks


## Historical measured GPU-resident profile — v0.1.20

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

## WaveCut integration candidate (2026-12-23)

The native Windows CUDA 13.4.92 SM89 source candidate (`6c28da7af`) was
compared with v0.1.26 on the maintainer's RTX 4090, using Muse-Glimmer 1.5
and Swift Qwen4 at 16K/64K/128K/200K context. All 32 measurements were
valid and all 16 matched output-token hashes agreed; 18/18 targeted CTests
passed. Qwen4 prefill improved by 3.27–7.12%, while Muse prefill stayed
within 1%. Decode results vary; 24 focused repeat measurements also matched all output hashes.
Muse converter tests passed 14/14. These source-candidate results are not exact v0.1.29 archive measurements.

[Full candidate evidence and limits](docs/performance/rtx4090-wavecut-2026-12-23.md) ·
[Raw numeric results](docs/performance/rtx4090-wavecut-2026-12-23.json).

## Selected historical evidence

Historical results are kept for reproducibility, not presented as current throughput.

| Release / topic | Evidence |
| --- | --- |
| MTP1207 update | [Model update](docs/performance/rtx4090-qwen4-mtp1207-2026-12-08.md) |
| v0.1.19 hardware / kernel A/B | [Performance](docs/performance/rtx4090-combined-profiles-2026-12-07.md) · [Quality](docs/performance/rtx4090-combined-quality-2026-12-07.md) |
| v0.1.16 near-1M text screen | [Release evidence](docs/releases/rtx4090-v0.1.16.md) |
| v0.1.15 Vision overlay | [Release evidence](docs/releases/rtx4090-v0.1.15.md) |
| Agentic coding | [DurableQueue case study](docs/performance/rtx4090-qwen4-durablequeue-2026-12-05.md) |
| Older releases and models | [Archived complete index](https://github.com/spk-c/ninfer-all-rtx4090/blob/d21235d9492d6b919507bf44de07bbd858ff0b1b/BENCHMARKS.md) |

[Methodology](docs/performance/methodology.md) · [All numeric reports](docs/performance/) ·
[Release history](CHANGELOG.md) · [Website benchmarks](https://spk-c.github.io/ninfer-all-rtx4090/benchmarks.html).
