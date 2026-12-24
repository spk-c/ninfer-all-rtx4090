# NInfer-all RTX 4090 — Qwen4, Muse-Glimmer & local LLM inference

Native C++/CUDA inference for **Qwen4-35B-A3B and Muse-Glimmer-1.5-30B on NVIDIA RTX 4090 (24 GB)**.
Windows and Linux, SM89 CUDA 12.9/13.4, DFlash2, MTP, vision, quantized KV cache,
long-context serving and an OpenAI-compatible local API. An independently maintained
fork of [NInfer-all](https://github.com/iamwavecut/ninfer-all), with reproducible
benchmarks and model-specific numerical validation.

[![Latest stable release](https://img.shields.io/github/v/release/spk-c/ninfer-all-rtx4090?label=stable%20release)](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)
[![Windows release pipeline](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/rtx4090-auto-release.yml/badge.svg)](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/rtx4090-auto-release.yml)
[![Qwen4](https://img.shields.io/badge/Qwen4-35B--A3B-615fff)](docs/qwen4-35b-a3b.md)
[![Muse-Glimmer](https://img.shields.io/badge/Muse--Glimmer-1.5--30B-615fff)](docs/muse-glimmer.md)
[![CUDA 12.9](https://img.shields.io/badge/CUDA-12.9-76B900)](docs/rtx4090-linux-release.md)
[![CUDA 13.4](https://img.shields.io/badge/CUDA-13.4-76B900)](docs/rtx4090.md)
[![Ada SM89](https://img.shields.io/badge/RTX%204090-SM89-76B900)](docs/rtx4090.md)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/spk-c/ninfer-all-rtx4090?style=flat)](https://github.com/spk-c/ninfer-all-rtx4090/stargazers)
[![Release downloads](https://img.shields.io/github/downloads/spk-c/ninfer-all-rtx4090/total?label=release%20downloads)](https://github.com/spk-c/ninfer-all-rtx4090/releases)

**[Download latest stable](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)** ·
[Website](https://spk-c.github.io/ninfer-all-rtx4090/) ·
[Hugging Face collection](https://huggingface.co/collections/SPK1337/ninfer-rtx-4090-qwen4-and-local-llm-models-6b0aa2a573427605f5acb6f8) ·
[Install](#install-with-your-package-manager) · [Qwen4 setup](#quick-start) · [Muse-Glimmer](#muse-glimmer-15-30b--native-support) ·
[GPU Unlock](#rtx-4090-gpu-unlock-optional) · [Benchmarks](#rtx-4090-benchmarks) · [Documentation](docs/README.md)

**[Latest stable runtime v0.1.29](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)** - Windows/Linux CUDA 12.9/13.4. [Download matrix and verification scope](https://spk-c.github.io/ninfer-all-rtx4090/#current-release-matrix) | [v0.1.29 release notes](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.29).

**v0.1.29:** Qwen4 context-image snapshot allocation recovery and corrected GPU availability checks in the regression suite. All four native archives passed hosted verification; exact v0.1.29 GPU inference has not been independently qualified.

**Introduced in v0.1.26:** Native Muse-Glimmer 1.5 30B support in the same NInfer executable as Qwen4, including INT8 KV cache, DFlash2, image input, streaming and tool calling. [Muse setup and qualification](docs/muse-glimmer.md).

**Stock RTX 4090 supported — no GPU unlock required.** Standard optimized CUDA
kernels are used by default on both stock and hardware-unlocked cards. All eight
experimental SM89 kernel switches are off unless explicitly enabled. NInfer
does not automatically detect the hardware unlock or modify firmware, voltage
or power limits. The optional switches select specialized kernels only where
applicable; all other operations retain standard routing. Experimental tuning
has not been fully qualified on locked cards.

[Changelog](CHANGELOG.md) · [Latest release](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)

## Muse-Glimmer 1.5 30B — native support

Available from **[v0.1.26 Stable](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.26)**. The same native NInfer server runs Qwen4 and Muse-Glimmer; no separate runtime is needed. Muse uses native v4 artifacts, its ATEM chat frontend, DFlash2 with a compatible attached drafter, quantized KV cache and image input.

| RTX 4090 qualification | Result |
| --- | ---: |
| Configured context | 204,800 tokens |
| Actual long-context prompt (source build) | 199,651 tokens |
| Long-context prefill / decode | 2,900 / 86.7 tok/s |
| Retrieved markers at both ends | Passed |
| Official Windows CUDA 13.4 archive | Muse and Qwen4 inference passed |

The long-context result is one retrieval smoke test on an IQ4_XS Muse artifact with DFlash2, not a general quality or performance benchmark. Four Windows/Linux release variants passed hosted verification; real GPU smoke tests used the Windows CUDA 13.4 archive. Model weights are separate.

[Source checkpoint](https://huggingface.co/HauhauCS/Muse-Glimmer-1.5-30B-Uncensored-HauhauCS-Aggressive) (HauhauCS, conversion required) · [Muse model guide and tested launch options](docs/muse-glimmer.md) · [Downloads](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.26).

## Fastest measured Qwen4 model — GSQ-RCO IQ3_S

**[Qwen4 Heretic V2 GSQ-RCO IQ3_S](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3) — our fastest measured Qwen4 model in the current matched DFlash2 comparison.** 606.0 tok/s mean decode (+26.6% vs UD-IQ4_XS), 617.9 tok/s at 200K input, 17.52 GB model artifact, BF16 vision and DFlash2 Q8_0; no MTP. Download the matching 21.76 GB Q8_0 Engram separately (39.28 GB total disk).

| Input tokens | IQ4_XS prefill | GSQ-RCO prefill | IQ4_XS decode | GSQ-RCO decode | Decode change |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 8,717.2 | 8,355.9 | 401.4 | 501.0 | +24.8% |
| 50,000 | 9,259.5 | 9,757.1 | 315.5 | 632.4 | +100.4% |
| 100,000 | 8,400.1 | 9,448.9 | 638.0 | 676.4 | +6.0% |
| 150,000 | 8,916.5 | 9,096.6 | 574.0 | 602.2 | +4.9% |
| 200,000 | 8,384.8 | 9,200.7 | 463.9 | 617.9 | +33.2% |
| Mean | 8,735.6 | 9,171.9 | 478.6 | 606.0 | +26.6% |

Matched on an unlocked RTX 4090 at 450 W, Ryzen 9 9950X3D, 64 GB DDR5-6000, Windows CUDA 13.4.92, NInfer v0.1.20 (b0a2ab3), device experts, INT8 KV, DFlash2 K6/0.6 and Q8_0 Engram. Three cold runs per model and context, greedy 256-token generation, reasoning off, context lookup enabled. Rates are arithmetic means; different output sequences and draft acceptance influence throughput. Stock GPU and Linux results have not been independently measured for this model.

[Full benchmarks, downloads and tested launch command](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3) · [Local comparison report](docs/performance/rtx4090-qwen4-heretic-gsq-rco-2026-12-08.md).

<a id="current-measured-gpu-resident-profile--v0120"></a>

## Previous IQ4_XS GPU-resident profile — v0.1.20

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

<a id="rtx-4090-gpu-unlock--v0119"></a>

## RTX 4090 GPU Unlock (optional)

Hardware unlock is not required for normal inference. The current measured
v0.1.20 experimental profile enables sparse tuning, hyper-connection tuning
and fusion; selective KV staging is a separate opt-in. The previous five-switch
Exact profile and all-kernel experiments are historical, not the current recommendation.

- [Current v0.1.20 setup and measured kernel profile](docs/performance/rtx4090-v020-qwen4-q8-device-2026-12-08.md)
- [GPU Unlock guide](https://spk-c.github.io/ninfer-all-rtx4090/gpu-unlock.html)
- [Historical v0.1.19 measurements](docs/performance/rtx4090-combined-profiles-2026-12-07.md)
  and [quality evidence](docs/performance/rtx4090-combined-quality-2026-12-07.md)
- External hardware project: [nv-uefi-unlocker](https://github.com/physicsdolphin/nv-uefi-unlocker).

To restore standard behavior, clear all experimental environment variables
(or set the eight SM89 switches and selective KV staging to 0) and restart.
The optional throughput probe is diagnostic only; automatic unlock-based
routing is not enabled. See [device profiles](docs/device-profiles.md).

## Qwen4-35B-A3B — native NInfer support

Qwen4 support includes GGUF conversion, native MTP, optional attached DFlash2,
and vision on compatible artifacts. [Qwen4 guide](docs/qwen4-35b-a3b.md) ·
[Dense Qwen4](docs/qwen4-dense.md).

### Recommended Qwen4 models

Download native NInfer v3 artifacts. The GSQ-RCO build includes vision and DFlash2 but no MTP; the three UD Heretic V2 builds include vision, MTP and DFlash2.

| Qwen4-35B-A3B model | Model size | Required Engram | Total disk size |
| --- | ---: | ---: | ---: |
| [Heretic V2 GSQ-RCO IQ3_S — fastest measured DFlash2](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3) | 17.52 GB | 21.76 GB (Q8_0) | 39.28 GB |
| [Heretic V2 UD-IQ3_S](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/resolve/main/Qwen4-Heretic-V2-IQ3_S-Vision-MTP-DFlash2-Q8_0.ninfer?download=true) — lower-memory alternative, legacy MTP | 19.73 GB | 11.52 GB | 31.25 GB |
| [Heretic V2 UD-IQ4_XS MTP1207 Q5_K](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/resolve/main/Qwen4-35B-A3B-Heretic-V2-UD-IQ4_XS-MTP1207-Q5_K-DFlash2-Q8_0-Vision.ninfer?download=true) — MTP-capable alternative | 21.96 GB | 11.52 GB | 33.48 GB |
| [Heretic V2 UD-IQ4_XS MTP1207 Q8_0](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/resolve/main/Qwen4-35B-A3B-Heretic-V2-UD-IQ4_XS-MTP1207-Q8_0-DFlash2-Q8_0-Vision.ninfer?download=true) — optional higher-precision MTP | 22.27 GB | 11.52 GB | 33.79 GB |
| [WaveCut UD-IQ4_XS](https://huggingface.co/WaveCut/Qwen4-35B-A3B-UD-IQ4_XS-NInfer-v3) — stock reference, MTP | 21.64 GB | 11.52 GB | 33.16 GB |

**GSQ-RCO:** download the [model](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3/resolve/main/Qwen4-35B-A3B-OS-Software-Heretic-V2-GSQ-RCO-IQ3_S-DFlash2-Q8_0-Vision-NInfer-v3.ninfer?download=true) and [Q8_0 Engram](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3/resolve/main/Qwen4-Engram-Q8_0.ninfer?download=true). **For the UD Heretic builds**, download one model plus the [shared IQ4_NL Engram table](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/resolve/main/Qwen4-Engram-IQ4_NL.ninfer?download=true). For the WaveCut reference, use its [matching upstream table](https://huggingface.co/WaveCut/Qwen4-35B-A3B-ngram-table-NInfer-v3). Sizes are decimal GB; total disk size is not VRAM usage. RTX 4090 24 GB + 64 GB system RAM is a practical starting point with host expert offloading. See the [Heretic V2 model card](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3) for setup, checksums and licensing; RadixArk now explicitly licenses DFlash2 under Apache-2.0.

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

Additional upstream reference models: [GSQ-RCO IQ2_S and IQ3_S](docs/qwen4-35b-a3b.md#published-artifacts). Upstream GSQ-RCO artifacts now include DFlash2; their published performance measurements are in the Qwen4 guide. Heretic V2 long-context RTX 4090 qualification is complete; the separate OS-Software Heretic V2 GSQ-RCO IQ3_S conversion has now been tested as described above; upstream reference artifacts are distinct.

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

## Advanced guides

[Q6_K hybrid inference](https://spk-c.github.io/ninfer-all-rtx4090/q6-hybrid.html) | [KV cache and prefix reuse](https://spk-c.github.io/ninfer-all-rtx4090/kv-cache.html) | [DFlash2 tuning](https://spk-c.github.io/ninfer-all-rtx4090/dflash2-guide.html) | [Local coding agents](https://spk-c.github.io/ninfer-all-rtx4090/coding-agents.html) | [NInfer vs llama.cpp](https://spk-c.github.io/ninfer-all-rtx4090/comparison.html).

## Quick start

For the fastest measured GSQ-RCO DFlash2 profile, use the [validated Windows launch command](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3#quick-start). It uses the separate Q8_0 Engram and does not support MTP. The following UD-IQ4_XS example remains available for MTP-capable or lower-host-memory setups.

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

The historical v0.1.20 Windows CUDA 13.4 archive results appear above. The [December 23 matched Muse and Swift Qwen4 source-candidate benchmarks](docs/performance/rtx4090-wavecut-2026-12-23.md) cover 16K through 200K context; they do not qualify the exact v0.1.29 archives.
See the [benchmark index](BENCHMARKS.md) for detailed methodology, current
measurements and selected historical references. Earlier releases use
different fixtures and must not be interpreted as current performance.
[Historical full benchmark index](https://github.com/spk-c/ninfer-all-rtx4090/blob/d21235d9492d6b919507bf44de07bbd858ff0b1b/BENCHMARKS.md).

## Supported models

Model-specific compatibility and memory requirements vary. The engine includes
Qwen3.5/3.6/3.8, Qwen4 and Flash-Next, Ternary Bonsai 2/2.5, Gemma 4, Flint,
DeepSeek-V4.1-Flash, Hy4-Flash, Edge0, Inkling 2 and Muse-Glimmer 1.5. Not all models fit in 24 GB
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
[Release matrix](docs/rtx4090-release-matrix.md) · [Active roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md).

All four native variants must pass hosted build, package, loader and checksum
verification before publication. Source-build GPU tests and exact-archive GPU
tests are distinct. Maintainer-approved stable releases may explicitly waive
additional GPU qualification; consult each release's evidence.

## Upstream and contributions

NInfer-all RTX 4090 is an independent repository with its own development, validation and release process. It retains the original NInfer-all Git history, multi-GPU engine, model support and documentation. Upstream changes can continue to be integrated through Git and validated against the RTX 4090 target. Credit goes to [iamwavecut/ninfer-all](https://github.com/iamwavecut/ninfer-all), [Neroued/ninfer](https://github.com/Neroued/ninfer), [Don-Chad/ninfer-3090](https://github.com/Don-Chad/ninfer-3090) and all [contributors](CONTRIBUTORS.md). Licensed under [Apache-2.0](LICENSE); redistributed CUDA libraries have separate NVIDIA terms.

Report reproducible RTX 4090 issues with your commit/version, driver, model artifact, launch flags and relevant logs using the [issue templates](https://github.com/spk-c/ninfer-all-rtx4090/issues/new/choose). Independent performance results, including negative results, are welcome. Start an issue before proposing an implementation; see [CONTRIBUTING.md](CONTRIBUTING.md).

For vulnerabilities, use the [security policy](SECURITY.md). For help, see
[Discussions](https://github.com/spk-c/ninfer-all-rtx4090/discussions).
