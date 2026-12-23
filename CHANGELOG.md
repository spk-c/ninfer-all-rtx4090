# Changelog

Release dates and links refer to published GitHub releases. See [latest stable](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest); historical entries do not imply current performance or GPU qualification. See [all releases](https://github.com/spk-c/ninfer-all-rtx4090/releases).

## v0.1.27 development notes

- Port 12 selected WaveCut upstream changes: Muse BF16 checkpoint and GGUF drafter conversion, packed INT4 prompt staging, sampled-token reuse, expert-cache miss ranking, partial GGUF tiles, joined expert sums, grid-sign optimization, adaptive draft costs, optional Q5_K cooperative loads and shared activation scales, and JSON UTF-8 fixes.
- Preserve the fork's measured SM89 routes and context buckets. Lossy W4A8/shared-scales and uncalibrated Q5_K cooperative routes remain opt-in.
- Native Windows RTX 4090 source qualification: 18/18 targeted CTests, 14/14 Muse converter tests, 56 valid paired benchmark measurements with 28 matching generated-token hash pairs. Swift Qwen4 prefill improved 3.27–7.12% in the main comparison; decode varies. Exact new package qualification is separate.

[Detailed paired measurements and limits](docs/performance/rtx4090-wavecut-2026-12-23.md).

## [v0.1.26](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.26) - 2026-12-23

- Native Muse-Glimmer 1.5 30B in the same executable as Qwen4; DFlash2, vision, INT8 KV, streaming and tool calling with compatible artifacts.
- Real 199,651-token retrieval smoke test on the source build; official Windows CUDA 13.4 archive passed both Muse and Qwen4 short inference tests. Four release variants verified by hosted CI.

[Model guide and qualification](docs/muse-glimmer.md).

## v0.1.25 development notes

- Backport RAM n-gram row prefetch, automatically selected only for the qualified Windows RTX 4090-class Qwen4-35B-A3B host-expert INT8 KV DFlash2 profile. Explicit opt-out remains available.
- Use the WDDM local-memory budget as an additional limit for expert delivery when available.
- Add experimental WaveCut bounded expert groups, visible-prefix QSA selection, workspace loan accounting and fixed-address elastic KV staging/expert-cache backing. These paths remain opt-in; this is not the full upstream elastic context allocator.
- Add regression tests and a reproducible loan-screen summarizer. The 960 MiB loan cap is an experimental Swift-specific option, not a universal preset.
- Windows CUDA 13.4 source build: 12 selected CTests passed; Swift and GSQ-RCO matched all recorded paired output hashes and short quality screens in the final default-selection control. Initial paired performance gains varied across runs; no full-suite, cross-platform or exact-release-archive qualification is claimed.

[Measurements and operating limits](docs/qwen3-8-flash-next.md) · [Windows build notes](docs/build-windows.md).

## [v0.1.22](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.22) - 2026-12-16

- Integrate Q6 hybrid checkpoints with shared context images, cache lineage and session handling.
- Improve SM89 cooperative GGUF paths and extend focused cache/kernel regression coverage.
- Repair Windows host CI FFmpeg release discovery.
- All four Windows/Linux CUDA archives passed hosted build, package, loader and checksum verification; exact-archive GPU inference was not independently qualified.

[Release scope and downloads](docs/releases/rtx4090-v0.1.22.md).

## [v0.1.21](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.21) - 2026-12-12

- Four Windows/Linux CUDA packages published and verified; Windows CUDA 13.4 also ran CPU CTest.
- See the linked release for exact source and qualification details.

## After v0.1.20 (documentation and distribution)

- December 8: Heretic V2 MTP1207 Q5_K and Q8_0 models, optional Q8_0 Engram, current measured Q8 GPU-resident profile and reproducible settings.
- WinGet ReleaseDate normalization and retry isolation (#118). Documentation/site cleanup; no new native release.

## [v0.1.20](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.20) — 2026-12-08

**SM89 tuning, cache and serving fixes** · Historical stable

- Qualified WaveCut speculative-round, scoring and Windows admission fixes; smaller geometry-sized MoE workspace (81 MiB in the measured case).
- Three-switch SM89 opt-in profile; selective KV staging remains opt-in. Valid authenticated shutdown JSON.
- Four native archives verified by CI. Exact Windows CUDA 13.4 Q8 Engram profile tested separately on the unlocked maintainer GPU. Other real-GPU variants and stock-card qualification remain open.

[Detailed release evidence](docs/releases/rtx4090-v0.1.20.md).

## [v0.1.19](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.19) — 2026-12-07

**Experimental SM89 unlock tuning** · Historical stable

- Optional BF16, MMQ, MoE, fixed accumulation, sparse attention and HC tuning; all eight switches off by default.
- Four Windows/Linux CUDA archives; experimental tuning was tested separately from the published archives.

[Detailed release evidence](docs/releases/rtx4090-v0.1.19.md).

## [v0.1.18](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.18) — 2026-12-06

**WaveCut integration and release matrix** · Historical stable

- Four native variants passed hosted build, packaging, loader and checksum verification; stable approved without exact-archive GPU inference qualification.

## [v0.1.17](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.17) — 2026-12-06

**Qwen4 prefetch synchronization** · Historical stable

- Qwen4 slot-pool CUDA event ordering fix; updated GSQ-RCO DFlash2 reference artifacts.

[Detailed release evidence](docs/releases/rtx4090-v0.1.17.md).

## [v0.1.16](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.16) — 2026-12-06

**Long-context memory improvements** · Historical stable

- QSA indexer memory and query-span changes, DFlash2 codebook conversion, Linux application profile.
- Exact archive text screen reached 985,854 actual input tokens with the IQ3_S model; not a 1M coding or Vision qualification.

[Detailed release evidence](docs/releases/rtx4090-v0.1.16.md).

## [v0.1.15](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.15) — 2026-12-05

**Vision overlay** · Historical stable

- Stream Vision weights from pinned RAM; improved media preparation and context-derived image budget. Overlay profiles are optional.

[Detailed release evidence](docs/releases/rtx4090-v0.1.15.md).

## [v0.1.14](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.14) — 2026-12-05

**Qwen4 profile validation** · Historical stable

- Measured resident hybrid/device profiles, DFlash2 K6 and INT8 KV settings; earlier tuning evidence kept with the release.

[Detailed release evidence](docs/releases/rtx4090-v0.1.14.md).

## [v0.1.13](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.13) — 2026-12-05

**Qwen4 correctness** · Historical release

- Batched first-token column selection, backend labeling, precision option checks and conservative Windows expert-cache sizing.

[Detailed release evidence](docs/releases/rtx4090-v0.1.13.md).

## [v0.1.12](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.12) — 2026-12-04

**Native Qwen4 and DFlash2** · Historical release

- Native Qwen4-35B-A3B conversion, MTP, DFlash2, Vision and Hy4-Flash support; dense Qwen4 synthetic-checkpoint validation.

[Detailed release evidence](docs/releases/rtx4090-v0.1.12.md).

## [v0.1.10](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.10) — 2026-12-03

**Earlier roadmap and Windows qualification** · Historical release

- Qwen3.8 long-context and Vision smoke evidence; earlier agentic replay and performance screens.

## Earlier releases and previews

[Complete release archive](https://github.com/spk-c/ninfer-all-rtx4090/releases) retains prior binaries, source tags, prereleases and evidence. Versions not published as public releases are not invented here.
