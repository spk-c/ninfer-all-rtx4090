# RTX 4090 Huihui: activation-only IQ3 MMQ prototype

2026-12-01, native Windows SM89; base runtime a6854c9d9, experiment source based on 4d3c1ea30. [Machine-readable evidence](rtx4090-huihui-iq3-activation-2026-12-01.json). This report archives a rejected opt-in experiment from [PR #75](https://github.com/spk-c/ninfer-all-rtx4090/pull/75), not a production release. The experimental implementation is retained at commit `b33a6a197a0d21963efe165934096316b27e66b2`; only evidence is carried into master.

## Actual launcher configuration

Read C:/ninfer-all/Start-NInfer-RTX4090-Optimiert.ps1 using -CheckOnly, rather than reusing the older RK4V4/K5 test profile. The launcher was not edited. All eight test starts used the same Huihui-Qwen3.8-27B-GSQ-RCO-IQ3S-Vision-DFlash2 artifact and the actual launcher arguments, except executable, isolated loopback port and request journal. RK8V4, logical context 196608, automatic KV capacity, 1024 MiB headroom, FP16 GDN, C1, DFlash2 K7, ngram24/min-match12, P4096, alternate prefix cache with 24576 MiB host cache, automatic profile, structured output, Vision overlay, xhigh reasoning and 16384 thinking budget. All starts sized 227008 physical KV tokens. Model SHA-256 verified against prior manifest; executable and runtime DLL are identical between control and prototype, only the kernels DLL differs.

## Implementation and synthetic screen

The original asynchronous weight/activation loop cannot directly stage 98-byte IQ3_XXS or 110-byte IQ3_S blocks in aligned 4/8/16-byte words. The new path retains the original weight decoder and arithmetic and double-buffers only the already-aligned activation tiles using cp.async. The three barriers per iteration preserve the existing dot-product order. No weight format or MoE dispatch change. SM89 only, J128, >=1024 columns divisible by 128, K divisible by 256, aligned activation and full row tiles, enough dynamic shared memory. The environment variable NINFER_IQ3_ACTIVATION_STAGE=1 is required. Default off.

The standalone probe compiled with CUDA 13.4.92 and compared 12 combinations: IQ3_S/IQ3_XXS, 17408x5120/5120x17408, T128/1024/4096. All 236453888 FP32 result values were bit-identical and finite. Each case used 12 alternating timed samples per arm; shared memory 57856 -> 76288 bytes. T1024 kernel gains 3.48–3.67%, T4096 gains 1.88–3.94%; T128 ranges -2.04% to +3.32%, hence not selected in serving. Synthetic same-arithmetic equivalence, not an independent high-precision oracle. [Probe instructions at the archived experiment commit](https://github.com/spk-c/ninfer-all-rtx4090/blob/b33a6a197a0d21963efe165934096316b27e66b2/bench/ops/iq3_activation_staging_sm89.md).

For the native model test, recompiled only the two IQ3 matrix translation units with the existing build's exact NVCC flags in an isolated source overlay, then linked a separate kernels DLL with the other original objects and libraries. The original CMake export list included six now-obsolete private lambda constructors; dumpbin confirmed they were not runtime imports and they were removed only from the experimental export list. Both type IDs (18 and 21) were confirmed by actual serving route markers. This is a local incremental DLL test, not a clean whole-repository build or release package. Production and sync binaries remain unchanged.

## Actual-model matched requests

Eight successful starts, 16 measured uncached requests, 512 output IDs each, greedy seed 42, ignore EOS. Distinct warmup excluded. Six candidate vs staged matched pairs, plus three released v0.1.8 vs candidate pairs and a disabled-experiment smoke. All input/output hashes match within every pair. AB/BA/AB for the three 32K comparisons. The two shorter public-code prompts are fixed tokenized raw completions, not scored coding tasks. The 128K comparison is a single feasibility pair. Repetitive fixed corpus inflates speculative decode rates; do not generalize those rates to coding.

| Prompt | Control prefill t/s | Staged prefill t/s | Gain | Control / staged wall s |
| --- | ---: | ---: | ---: | ---: |
| 32K rep0 | 3797.45 | 3849.60 | +1.37% | 9.316 / 9.200 |
| 32K rep1 | 3802.90 | 3836.66 | +0.89% | 9.295 / 9.223 |
| 32K rep2 | 3792.21 | 3822.23 | +0.79% | 9.354 / 9.279 |
| Code review MMQ (6857 IDs) | 4045.74 | 4093.78 | +1.19% | 4.256 / 4.230 |
| Code review scheduler (11502 IDs) | 4001.30 | 4043.48 | +1.05% | 6.649 / 6.607 |
| 128K (131072 IDs) | 2955.94 | 2967.18 | +0.38% | 45.277 / 45.103 |

Median paired 32K prefill +0.89%; median paired wall reduction 0.80%. Decode rate changes small, no meaningful decode improvement. The disabled experimental DLL matched control token IDs and emitted no experimental route markers. Max sampled board memory across all starts 22667 MiB, temperature 78.47 C. No allocation failures or crashes in these tests.

## Disposition (2026-12-03)

**Closed: investigated and rejected for production.** The 0.89% median 32K prefill gain, 0.80% median wall-time reduction and single-pair 0.38% 128K prefill gain fall below the roadmap's 5% model-level performance gate. There is no meaningful decode improvement. Dynamic shared memory rises from 57,856 to 76,288 bytes (+31.9%), adding potential occupancy and maintenance costs. The independent numerical oracle, BF16/store/accumulate/partial coverage, CUDA Graph regression tests, clean full native build and representative long-agent replay were not completed for this prototype; its skipped PR CI is not a pass. These are limitations of the experiment, not requirements to release the unchanged production implementation.

Preserve the original branch and commit, probe, and machine-readable measurements for future research; do not merge the experimental kernel, dispatch or environment switch. No production configuration, launcher or release is changed. No further work on this particular approach is planned unless new evidence supports a materially better model-level gain and full correctness qualification. This rejected experiment is not a release blocker.
