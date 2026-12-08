# NInfer-all RTX 4090 — Qwen4 & local LLM inference

Native C++/CUDA inference for **Qwen4-35B-A3B on NVIDIA RTX 4090 (24 GB)**.
Windows and Linux, SM89 CUDA 12.9/13.4, DFlash2, MTP, vision, quantized KV cache,
long-context serving and an OpenAI-compatible local API. An independently maintained
fork of [NInfer-all](https://github.com/iamwavecut/ninfer-all), with reproducible
benchmarks and model-specific numerical validation.

[![Latest stable release](https://img.shields.io/github/v/release/spk-c/ninfer-all-rtx4090?label=stable%20release)](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)
[![Windows release pipeline](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/rtx4090-auto-release.yml/badge.svg)](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/rtx4090-auto-release.yml)
[![Qwen4](https://img.shields.io/badge/Qwen4-35B--A3B-615fff)](docs/qwen4-35b-a3b.md)
[![CUDA 12.9](https://img.shields.io/badge/CUDA-12.9-76B900)](docs/rtx4090-linux-release.md)
[![CUDA 13.4](https://img.shields.io/badge/CUDA-13.4-76B900)](docs/rtx4090.md)
[![Ada SM89](https://img.shields.io/badge/RTX%204090-SM89-76B900)](docs/rtx4090.md)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/spk-c/ninfer-all-rtx4090?style=flat)](https://github.com/spk-c/ninfer-all-rtx4090/stargazers)
[![Release downloads](https://img.shields.io/github/downloads/spk-c/ninfer-all-rtx4090/total?label=release%20downloads)](https://github.com/spk-c/ninfer-all-rtx4090/releases)

**[Download latest stable](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)** ·
[Website](https://spk-c.github.io/ninfer-all-rtx4090/) ·
[Hugging Face collection](https://huggingface.co/collections/SPK1337/ninfer-rtx-4090-qwen4-and-local-llm-models-6b0aa2a573427605f5acb6f8) ·
[Install](#install-with-your-package-manager) · [Qwen4 setup](#quick-start) ·
[GPU Unlock](#rtx-4090-gpu-unlock--v0119) · [Benchmarks](#rtx-4090-benchmarks) · [Documentation](docs/README.md)

**Current stable runtime: [v0.1.20](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.20)** (December 8, 2026). Windows/Linux CUDA 12.9/13.4 packages; see release notes for qualification scope.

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

## RTX 4090 GPU Unlock — v0.1.19

**[v0.1.19 (historical release)](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.19)** integrates SM89 Unlock dev.1 and subsequent experimental kernel work. Normal RTX 4090 cards retain the standard paths: all eight experimental switches are **off by default**. NInfer itself does not unlock hardware or change firmware, voltage or power limits.

**[GPU Unlock benchmarks and setup](https://spk-c.github.io/ninfer-all-rtx4090/gpu-unlock.html)** · [Release notes](docs/releases/rtx4090-v0.1.19.md)

### Locked vs unlocked GPU — prefill (tokens/s)

Qwen4-35B-A3B Heretic V2 UD-IQ4_XS, RTX 4090 24 GB, Ryzen 9 9950X3D, 64 GB DDR5, CUDA 13.4.92, DFlash2 K6, INT8 KV cache, GPU-resident experts, 450 W power limit. Measurements from December 6–7, 2026 development builds.

| Input context | GPU locked | GPU unlocked | Unlocked + all kernels | Unlocked + Exact kernels |
| --- | ---: | ---: | ---: | ---: |
| 16K | 9,430 | 9,920 | 8,990 | **10,320** |
| 64K | 9,310 | 8,830 | 9,600 | **9,803** |
| 128K | 8,090 | 8,140 | 8,822 | **9,201** |
| 200–204K | 6,000 | 7,360 | 8,433 | **8,783** |

### Locked vs unlocked GPU — decode (tokens/s)

| Input context | GPU locked | GPU unlocked | Unlocked + all kernels | Unlocked + Exact kernels |
| --- | ---: | ---: | ---: | ---: |
| 16K | 332.70 | 333.80 | 334.92 | **341.34** |
| 64K | 286.30 | 281.00 | 306.88 | **320.58** |
| 128K | 304.10 | 303.70 | 450.79 | **532.60** |
| 200–204K | 254.10 | 255.30 | 391.41 | **435.65** |

**Comparison scope:** The first two columns are the earlier matched hardware A/B at chunk 1024, with identical prompts and output hashes. The last two columns use a different prompt fixture, server runtime, 128 generated tokens and chunk 4096. The observed 200–204K endpoints (6,000 → 8,783 prefill and 254.10 → 435.65 decode tok/s) are approximately +46.4% and +71.4% across different runs, **not isolated unlock or kernel speedups**. For hardware-only effects compare the first two columns; for kernel effects use the matched A/B below. DFlash2 acceptance and request geometry affect decode throughput.

### Matched kernel A/B — unlocked GPU, chunk 4096

Same experimental binary, prompts, model/table bytes and 450 W cap. Clocks, temperature and desktop load were not controlled.

| Input tokens | Prefill base | Prefill Exact | Change | Decode base | Decode Exact | Change |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16,384 | 9,857.35 | 10,320.17 | +4.70% | 341.51 | 341.34 | -0.05% |
| 65,536 | 9,510.79 | 9,802.85 | +3.07% | 293.41 | 320.58 | +9.26% |
| 131,072 | 8,977.81 | 9,201.25 | +2.49% | 536.54 | 532.60 | -0.73% |
| 204,000 | 8,285.04 | 8,782.57 | +6.01% | 429.09 | 435.65 | +1.53% |

The reversed-order 204K repeat measured +2.63% prefill and -2.44% decode. Cold-prefill gains were reproducible in these two pairs; decode gains were not consistent. Exact is a measured candidate, not a universal optimum.

### Quality validation

| Metric | Baseline | Exact |
| --- | ---: | ---: |
| Held-out perplexity (62,718 tokens) | 5.897526 | 5.897526 |
| Extended corpus perplexity (391,000 tokens) | 5.024903 | 5.024903 |
| Long-prefix, chunk 4096 perplexity (9,216 scored tokens) | 4.704503 | 4.704503 |
| Agentic coding functional tests | 96/102 (94.12%) | 96/102 (94.12%) |
| Fully solved coding tasks | 10/12 | 10/12 |
| Agentic coding wall time | 27.27 s | 27.30 s |

49/49 identical aggregated NLL windows across 462,934 scored tokens (corpora may overlap), identical source code on all 12 tasks and identical tool-call arguments. Long-prefix scoring reached 48K, not 204K. No observed quality regression in these bounded tests; no universal quality or coding-speed claim.

### Optional hardware GPU unlock (external projects)

For the UEFI-based hardware unlock used in our Windows development tests, see **[physicsdolphin/nv-uefi-unlocker](https://github.com/physicsdolphin/nv-uefi-unlocker)** ([releases](https://github.com/physicsdolphin/nv-uefi-unlocker/releases)). The related [Zagitta/gpu-unlock](https://github.com/Zagitta/gpu-unlock) repository documents GPU-unlock research and community benchmarks; it is a separate project, not the NInfer kernel implementation.

Follow the respective project's compatibility, boot and recovery instructions. Hardware unlocking is optional, experimental and not required for normal NInfer operation. The environment variables below only select NInfer software kernels; they do not unlock the GPU.

### Enable the experimental Exact profile (optional)

In the same PowerShell session, before launching a fresh `ninfer-serve.exe` process:

```powershell
$env:NINFER_SM89_FIXED_TUNE = "1"
$env:NINFER_SM89_SPARSE_TUNE = "1"
$env:NINFER_SM89_SPARSE_STREAM_TUNE = "1"
$env:NINFER_SM89_HC_TUNE = "1"
$env:NINFER_SM89_HC_FUSE = "1"
$env:NINFER_SM89_UNLOCK_LT = "0"
$env:NINFER_SM89_MMQ_TUNE = "0"
$env:NINFER_SM89_MOE_TUNE = "0"
```

Use the [full setup guide](https://spk-c.github.io/ninfer-all-rtx4090/gpu-unlock.html) for Windows BAT, PowerShell, Linux, external hardware-unlock guidance and benchmark reproduction. Set all eight variables to 0 and restart to restore standard routing. Chunk 4096 at 200K leaves limited VRAM headroom; start with 2048 or a shorter context if necessary.

These are development-build measurements, not GPU verification of the exact v0.1.19 release archives. Linux GPU inference, locked-card qualification and 500/550 W benchmarks remain pending for this release. The later development roadmap is not included in these figures.

[Detailed performance report](docs/performance/rtx4090-combined-profiles-2026-12-07.md) · [Quality report](docs/performance/rtx4090-combined-quality-2026-12-07.md) · [Benchmark runner](bench/ops/sm89_combined_profile.ps1) · [Upstream discussion](https://github.com/iamwavecut/ninfer-all/issues/675).

## Qwen4-35B-A3B — native NInfer support

Qwen4 support includes GGUF conversion, native MTP, optional attached DFlash2,
and vision on compatible artifacts. [Qwen4 guide](docs/qwen4-35b-a3b.md) ·
[Dense Qwen4](docs/qwen4-dense.md).

### Recommended Qwen4 models

Download native NInfer v3 artifacts; no conversion or separate LoRA is required for the three Heretic V2 builds. All include vision, native MTP and an attached DFlash2 Q8_0 drafter.

| Qwen4-35B-A3B model | Model size | Required Engram | Total disk size |
| --- | ---: | ---: | ---: |
| [Heretic V2 UD-IQ3_S](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/resolve/main/Qwen4-Heretic-V2-IQ3_S-Vision-MTP-DFlash2-Q8_0.ninfer?download=true) — lower-memory alternative, legacy MTP | 19.73 GB | 11.52 GB | 31.25 GB |
| [Heretic V2 UD-IQ4_XS MTP1207 Q5_K](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/resolve/main/Qwen4-35B-A3B-Heretic-V2-UD-IQ4_XS-MTP1207-Q5_K-DFlash2-Q8_0-Vision.ninfer?download=true) — recommended | 21.96 GB | 11.52 GB | 33.48 GB |
| [Heretic V2 UD-IQ4_XS MTP1207 Q8_0](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/resolve/main/Qwen4-35B-A3B-Heretic-V2-UD-IQ4_XS-MTP1207-Q8_0-DFlash2-Q8_0-Vision.ninfer?download=true) — optional higher-precision MTP | 22.27 GB | 11.52 GB | 33.79 GB |
| [WaveCut UD-IQ4_XS](https://huggingface.co/WaveCut/Qwen4-35B-A3B-UD-IQ4_XS-NInfer-v3) — stock reference, MTP | 21.64 GB | 11.52 GB | 33.16 GB |

**Download one Heretic model plus the [shared IQ4_NL Engram table](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/resolve/main/Qwen4-Engram-IQ4_NL.ninfer?download=true).** For the WaveCut reference, use its [matching upstream table](https://huggingface.co/WaveCut/Qwen4-35B-A3B-ngram-table-NInfer-v3). Sizes are decimal GB; total disk size is not VRAM usage. RTX 4090 24 GB + 64 GB system RAM is a practical starting point with host expert offloading. See the [Heretic V2 model card](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3) for setup, checksums and licensing; RadixArk now explicitly licenses DFlash2 under Apache-2.0.

Optional [Q8_0 Engram (21.76 GB)](https://huggingface.co/WaveCut/Qwen4-35B-A3B-ngram-table-NInfer-v3/resolve/92204f96be61cf515011bebe002f70685f4e0f5c/Qwen4-35B-A3B-ngram-table-Q8_0-ninfer-v3.ninfer?download=true) from WaveCut (Apache-2.0) is a higher-precision alternative; IQ4_NL remains recommended on 64 GB RAM. Q8_0 Engram is independent of MTP precision and needs 10.24 GB more disk/RAM when resident. No quality advantage has been established. Use one table only. The previous IQ4_XS is preserved on [legacy-mtp](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/tree/legacy-mtp).

### MTP1207 model update (December 8, 2026)

All 32,223 non-MTP binding payloads match the previously published IQ4_XS model; DFlash2, target and vision weights are unchanged. Q5_K direct C++ XHigh MTP throughput was 259.3 vs 235.1 tok/s (+10.3%) with host experts; Q8_0 reached 255.3, DFlash2 306.8. Separate device-expert DFlash2 A/B: 488.9 vs 488.7 tok/s; three of three C++ tasks passed on both. Qwen Code 0.29.5 passed 26/26 assertions for each DFlash2 variant. Four basic image/text smoke tests passed. Linux, CUDA 12.9, locked GPUs and broad quality suites were not independently qualified for this update.

| Context | Old DFlash2 decode | New Q5_K DFlash2 decode | Old prefill | New prefill |
| --- | ---: | ---: | ---: | ---: |
| 16K | 237.4 | 236.1 | 9779.8 | 9710.8 |
| 64K | 249.3 | 248.7 | 9478.1 | 9410.5 |
| 128K | 236.0 | 235.6 | 9049.6 | 9052.3 |
| 200K | 238.1 | 237.6 | 8569.8 | 8564.7 |

All rates in tok/s. RTX 4090 unlocked, Windows CUDA 13.4 source build 74f443001, device experts, INT8 KV, chunk 4096, DFlash2 K6/0.6, vision disabled. ABBA, four cold-cache measurements per model and context, 256 output tokens; deterministic output hashes matched. Not an exact stable archive benchmark or a universal speed claim.

[Full measurements and provenance](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/blob/main/BENCHMARKS-MTP1207.md) · [Previous model](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/tree/legacy-mtp).

Additional upstream reference models: [GSQ-RCO IQ2_S and IQ3_S](docs/qwen4-35b-a3b.md#published-artifacts). Upstream GSQ-RCO artifacts now include DFlash2; their published performance measurements are in the Qwen4 guide. Heretic V2 long-context RTX 4090 qualification is complete; fork-specific GSQ-RCO tests remain pending.

Upstream NVFP4 conversion and SM89-compatible side-stream support are introduced in v0.1.18; GPU qualification is pending. See the [Qwen4 guide](docs/qwen4-35b-a3b.md#from-a-modelopt-nvfp4-checkpoint).

## Install with your package manager

[![npm](https://img.shields.io/npm/v/ninfer-rtx4090?logo=npm&label=npm&color=CB3837)](https://www.npmjs.com/package/ninfer-rtx4090)
[![PyPI](https://img.shields.io/pypi/v/ninfer-rtx4090?logo=pypi&label=PyPI&color=3775A9)](https://pypi.org/project/ninfer-rtx4090/)
[![GHCR](https://img.shields.io/badge/Docker-GHCR-2496ED?logo=docker&logoColor=white)](https://github.com/spk-c/ninfer-all-rtx4090/pkgs/container/ninfer-all-rtx4090)
[![Distribution CI](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/package-distribution.yml/badge.svg)](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/package-distribution.yml)

**No local compilation.** Install a lightweight launcher with npm or PyPI, then let it download the checksum-verified native SM89 build. Model weights are separate.

```sh
npm install -g ninfer-rtx4090
ninfer doctor
ninfer setup
```

Or use Python 3.12+:

```sh
python -m pip install ninfer-rtx4090
ninfer doctor
ninfer setup
```

| Distribution | Install / registry | Platform |
| --- | --- | --- |
| [npm](https://www.npmjs.com/package/ninfer-rtx4090) | `npm install -g ninfer-rtx4090` | Windows / Linux |
| [PyPI](https://pypi.org/project/ninfer-rtx4090/) | `python -m pip install ninfer-rtx4090` | Windows / Linux |
| [Docker / GHCR](https://github.com/spk-c/ninfer-all-rtx4090/pkgs/container/ninfer-all-rtx4090) | [CUDA 12.9 / 13.4 images](docs/package-managers.md#docker--ghcr) | Linux containers |
| [Scoop](docs/package-managers.md#scoop) | [CUDA 12.9 manifest](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest/download/ninfer-rtx4090.json) · [CUDA 13.4 manifest](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest/download/ninfer-rtx4090-cuda13.json) | Windows |
| [Chocolatey](https://community.chocolatey.org/packages/ninfer-rtx4090) | `choco install ninfer-rtx4090` (after approval) | Windows |
| [WinGet](https://github.com/microsoft/winget-pkgs/pulls?q=is%3Apr+SPKC.NInferRTX4090) | `winget install --id SPKC.NInferRTX4090 --exact` (after approval) | Windows |

Registry versions may lag the GitHub release while automated publishing runs. For Docker, pull the current published stable CUDA 13.4 image with `docker pull ghcr.io/spk-c/ninfer-all-rtx4090:latest`. Use `:cuda12.9` for the CUDA 12.9 runtime, or a versioned tag for reproducible deployments.

**[Full installation and update guide →](docs/package-managers.md)** · [Driver and CUDA requirements](docs/package-managers.md#requirements) · [Manual downloads](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)

npm requires Node.js 22+ and `tar`; PyPI requires Python 3.12+. Both select CUDA 12.9 or 13.4 automatically. Chocolatey and WinGet are subject to registry approval. For exact registry availability and moderation, see the [package manager guide](docs/package-managers.md).

For portable binaries, choose **one** OS/CUDA variant on the
[latest stable release page](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)
(Windows x64 or Linux x64, CUDA 12.9 or 13.4). Download the matching checksum
manifest and all numbered parts. [Windows archive guide](docs/release-archive-windows.md) ·
[Linux archive guide](docs/release-archive-linux.md). Native archives are separate
from model weights. Release-specific qualification is recorded in the release notes.

## Quick start

**Windows PowerShell:**

```powershell
hf download SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3 Qwen4-35B-A3B-Heretic-V2-UD-IQ4_XS-MTP1207-Q5_K-DFlash2-Q8_0-Vision.ninfer Qwen4-Engram-IQ4_NL.ninfer --local-dir .
ninfer-serve.exe .\Qwen4-35B-A3B-Heretic-V2-UD-IQ4_XS-MTP1207-Q5_K-DFlash2-Q8_0-Vision.ninfer --ngram-table .\Qwen4-Engram-IQ4_NL.ninfer --model-id qwen4-35b-a3b --host 127.0.0.1 --port 8080 --max-context 32768 --max-concurrency 1 --prefill-chunk 4096 --spec dflash2 --draft-tokens 6 --draft-min-p 0.6 --expert-residency host --expert-cache-mib 9500 --ngram-residency ram --kv-dtype int8 --kv-resident 32768 --host-cache-mib 4096 --default-reasoning-effort xhigh --cuda-graph --structured-output
```

The MTP1207 Q5_K text-only example starts at 32K. For MTP instead of DFlash2, use `--spec mtp --draft-tokens 2 --draft-min-p 0.9`. Increase context only after checking memory.
For the measured IQ4_XS V2 on RTX 4090, use the [resident hybrid INI](configs/rtx4090-qwen4-iq4xs-hybrid.ini)
(13,000 MiB cache request) or [resident device INI](configs/rtx4090-qwen4-iq4xs-device.ini).
Both use DFlash2 K6/0.6, INT8 KV and a configured 204,800-position limit.

Qwen Code and other OpenAI-compatible clients use **http://127.0.0.1:8080/v1**,
model ID **qwen4-35b-a3b**. Keep the API bound to localhost unless remote access
is explicitly secured.

### Vision overlay (v0.1.15 or later)

v0.1.15 adds streamed Vision weights in pinned host RAM. This keeps
vision available without permanently storing all tower weights in VRAM. Image
encoding transfers more data; actual memory and performance depend on the profile.

```text
--vision --vision-residency overlay --vision-max-merged 1024
```

[Hybrid overlay INI](configs/rtx4090-qwen4-iq4xs-hybrid-overlay.ini) ·
[Device overlay INI](configs/rtx4090-qwen4-iq4xs-device-overlay.ini).
The resident hybrid profile remains the documented baseline. Overlay profiles
are opt-in; the 14,000 MiB hybrid cache request is an initial candidate, not a
general default. Check the release version before using overlay: v0.1.14 and
earlier do not support it for Qwen4.

## RTX 4090 benchmarks

**v0.1.16 exact Windows CUDA 13.4 archive: 985,854 actual prompt tokens at a 1,048,576-position limit on one RTX 4090.** Heretic V2 IQ3_S reached 162.9 tok/s DFlash2 K6 vs 145.5 MTP K3; 289.0 tok/s at 247,566 input tokens. All 16 text CLI cells passed, with matching same-model/prompt output hashes. Single-run screen, not a coding-quality benchmark. [Full results](docs/releases/rtx4090-v0.1.16.md).


Heretic V2 UD-IQ4_XS, RTX 4090, Ryzen 9 9950X3D, 64 GB RAM, Windows CUDA 13.4,
INT8 KV, DFlash2 K6. Local source builds, not exact published archive GPU tests.

| v0.1.15 device experts, cold 200K actual input | Resident | Overlay |
| --- | ---: | ---: |
| Time to first token | 32.60 s | 26.99 s |
| Long-request decode | 276.52 tok/s | 275.80 tok/s |
| Mixed weighted decode | 362.99 tok/s | 364.06 tok/s |
| Free VRAM after startup | 306 MiB | 828 MiB |

Single fresh-server pair; identical fixed reply hashes. Overlay enabled the
regular grouped 2K prefill span without the experimental shared-span switch.

| v0.1.15 hybrid, separate 65K test mix | Mixed decode | Effective cache |
| --- | ---: | ---: |
| Resident, request 13,000 MiB | 287.63 tok/s | 12,762 MiB |
| Overlay, request 13,000 MiB | 296.43 tok/s | 12,872 MiB |
| Overlay, request 14,000 MiB | 301.59 tok/s | 13,666 MiB |
| Overlay, request 16,000 MiB | 299.21 tok/s | 13,666 MiB |

All six initial serving arms passed 12/12 tool tasks; no engine recoveries.
These are one-pass screens, not repeated A/B evidence or a universal coding
speed guarantee. The local real-model DFlash2 resident/overlay vision parity
test and the resident shared-span BF16 oracle passed. Image encode was slower.

Earlier v0.1.14 measurements: 288.8 vs 339.1 tok/s (hybrid/device, eight-request
mix); a separate 128K mixed device run reached 370.30 tok/s. Mixed throughput
does not represent sustained decode at 200K. The [DurableQueue coding case
study](docs/performance/rtx4090-qwen4-durablequeue-2026-12-05.md) reports real
sessions, including independent audit limitations.

[Full v0.1.15 results](docs/releases/rtx4090-v0.1.15.md) ·
[v0.1.14 results](docs/releases/rtx4090-v0.1.14.md) ·
[Benchmark index](BENCHMARKS.md) · [Methodology](docs/performance/methodology.md) ·
[Historical full README](docs/archive/README-2026-12-05.md).

## Supported models

Model-specific compatibility and memory requirements vary. The engine includes
Qwen3.5/3.6/3.8, Qwen4 and Flash-Next, Ternary Bonsai 2/2.5, Gemma 4, Flint,
DeepSeek-V4.1-Flash, Hy4-Flash, Edge0 and Inkling 2. Not all models fit in 24 GB
or have been tested by this fork. Use supported converted native artifacts.

[All model artifacts and upstream details](docs/archive/README-2026-12-05.md#supported-models) ·
[Documentation index](docs/README.md#model-artifacts) ·
[GGUF conversion](docs/gguf.md) · [Inkling 2](docs/inkling2.md) ·
[GPU support](docs/gpus.md).

## Built-in live monitoring dashboard

Open **http://127.0.0.1:8080/monitor** after starting the server. Read-only
telemetry includes token rates, KV occupancy, recent request metadata and
optional NVML sensors. [Monitor guide](docs/monitor-dashboard.md).

## Docker

```sh
docker pull ghcr.io/spk-c/ninfer-all-rtx4090:latest
```

Use the matching CUDA tag and NVIDIA Container Toolkit; see the [container
instructions](docs/package-managers.md#docker--ghcr). The full upstream Docker
and multi-GPU instructions are in the [historical reference](docs/archive/README-2026-12-05.md#docker).

## Building

Requirements: Visual Studio 2022 C++ Build Tools, CMake, Ninja, CUDA 13.4, a compatible NVIDIA driver and the documented project dependencies.

```powershell
git clone https://github.com/spk-c/ninfer-all-rtx4090.git
cd ninfer-all-rtx4090
.\scripts\build-rtx4090.ps1 -Test
.\build-rtx4090\apps\ninfer-calibrate.exe --device 0 --detail
```

The wrapper uses a separate `build-rtx4090` directory. Follow the [RTX 4090 guide](docs/rtx4090.md) for dependency setup and alternate toolkit versions.

[Linux build](docs/build-linux.md) · [Windows build](docs/build-windows.md) ·
[CLI reference](docs/cli.md) · [Serving APIs](docs/serving.md) ·
[Upstream build reference](docs/archive/README-2026-12-05.md#building).

## Release and development status

[Latest stable downloads](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest) ·
[All releases](https://github.com/spk-c/ninfer-all-rtx4090/releases) ·
[Release matrix](docs/rtx4090-release-matrix.md) · [Active roadmap](roadmap.md).

All four native variants must pass hosted build, package, loader and checksum
verification before publication. Source-build GPU tests and exact-archive GPU
tests are distinct. Maintainer-approved stable releases may explicitly waive
additional GPU qualification; consult each release's evidence.

## Upstream and contributions

NInfer-all RTX 4090 is an independent repository with its own development, validation and release process. It retains the original NInfer-all Git history, multi-GPU engine, model support and documentation. Upstream changes can continue to be integrated through Git and validated against the RTX 4090 target. Credit goes to [iamwavecut/ninfer-all](https://github.com/iamwavecut/ninfer-all), [Neroued/ninfer](https://github.com/Neroued/ninfer), [Don-Chad/ninfer-3090](https://github.com/Don-Chad/ninfer-3090) and all [contributors](CONTRIBUTORS.md). Licensed under [Apache-2.0](LICENSE); redistributed CUDA libraries have separate NVIDIA terms.

Report reproducible RTX 4090 issues with your commit/version, driver, model artifact, launch flags and relevant logs using the [issue templates](https://github.com/spk-c/ninfer-all-rtx4090/issues/new/choose). Independent performance results, including negative results, are welcome. Start an issue before proposing an implementation; see [CONTRIBUTING.md](CONTRIBUTING.md).

For vulnerabilities, use the [security policy](SECURITY.md). For help, see
[Discussions](https://github.com/spk-c/ninfer-all-rtx4090/discussions).
