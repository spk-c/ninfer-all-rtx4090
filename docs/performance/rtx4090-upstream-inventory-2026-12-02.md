# RTX 4090 Huihui upstream inventory

Local qualification branch `perf/rtx4090-qwen-roadmap` starts at the current fork master. The original workspace was on a different master, `a5a9733db48a2c2523107111ce457e58b015a964`, tracking `spk-c/ninfer-all`. The roadmap uses a separate worktree.

| Repository | Fetch reference | Full revision |
| --- | --- | --- |
| [spk-c/ninfer-all-rtx4090](https://github.com/spk-c/ninfer-all-rtx4090) | `origin/master` | `001f0a984ba6d29faeee1e2300d84de25d3ef719` |
| [iamwavecut/ninfer-all](https://github.com/iamwavecut/ninfer-all) | `wavecut/master` | `6a5a4feb122c05b9b5a110ab67bb88d744c48240` |
| [Neroued/ninfer](https://github.com/Neroued/ninfer) | `roadmap-neroued/master` | `22c225b6017d228ed21c9bf1464d3d9ff24b46de` |
| [UDPSendToFailed/ninfer-4090](https://github.com/UDPSendToFailed/ninfer-4090) | `roadmap-udp/HEAD` | `686e878c9d9233a1fc023143db42fc2c7b72cde3` |
| [sergiuszm/ninfer-4090](https://github.com/sergiuszm/ninfer-4090) | `roadmap-sergiuszm/HEAD` | `7f47a62282b8e9d3c3b03bd6750d0bfe37e9bb66` |

| Roadmap | Candidate, route and current decision |
| --- | --- |
| R02.1 | Fork PR [#73](https://github.com/spk-c/ninfer-all-rtx4090/pull/73), `30e4038b3f67763e23f3bb76ff2dc9a7e97570ee`. Applied SLP-DEV1's six benchmark-only changes in local commit `a4c4913ea`, preserving changes added to other files under `bench/agentic_ab` by master. All 15 PR tests passed on this base. |
| R05.1 | Fork PR [#75](https://github.com/spk-c/ninfer-all-rtx4090/pull/75), `b33a6a197a0d21963efe165934096316b27e66b2`. Opt-in activation staging in GGUF IQ3_S/IQ3_XXS J128 at widths divisible by 128 from 1024. Historical 32K paired median wall time decreased 0.80%, and prefill improved 0.89%. The one 128K pair gained 0.38% prefill. The checked probe compared the original arithmetic, with independent oracle and real coding gates still open. Keep this PR out of the integration branch. |
| R06.1 | UDPSendToFailed `18ee68515483aec05a2c7428df7d0d72078903d8` forks native Q4 query/key and Q5 gate/value launches in `q4_q5_attn_input_small_t.cu`. The current artifact uses those native formats in Vision only, whose projections have separate key, value, query, output and MLP roles. The target text path already has graph forks for GGUF gate versus query/key normalization and GDN output gate versus convolution/recurrence in `src/models/qwen3_5/execution/text.cpp`. Identify a measured opportunity among the remaining dependencies before adding a fork. |
| R07.3 | The artifact's DFlash2 component uses native `q8_g32_fp16` for feature projection (5120×25600), attention Q/K/V and context K/V (6144×5120), output (5120×4096) and FFN (34816×5120 and 5120×17408). Existing Q8 unified implementations cover several of these shapes. Actual route IDs and small-width performance remain open. |
| R09.1 | Neroued `58a549986a3f6a87701c69d4dd829f69a389a728` models proposal rows, active target columns, route geometry and separate context buckets with startup calibration and online updates. Current `src/runtime/contract/mtp_adaptive.h` already contains survival, cost fitting and hysteresis. DFlash2's masked controller currently probes two widths and buckets by request count and context. Evaluate the extra phase and geometry predictors against the existing controller before proposing a port. |
| R10.1 | Neroued `65148de2a033b510028717fb944f5ec2172b2736` changes the representation to BF16 keys and FP32 deltas/decays and qualifies the new arithmetic for RTX 5090 and DGX Spark. This changes the recurrence contract. Existing SM89 raw-input replay remains the control. The separate BF16 state proposal is `ed0dcce75e90481f815f3cd73bc517f028dc56f9`. |
| R18.1 | Wavecut fork merge-base `a30a990d16da5bb0063cc6f0d7b82060c12daadc`. The eight newer commits comprise PRs #607 and #608. The latest published Wavecut archive, 2026-12-02.1, points to `d5af4f38be41384ad13444aa26b2bc1dd5a12eb6`. |
| R18.2–3 | Wavecut #607, `5f78c96e2929125a6bde7ae87f21566a6dad4a63` (Valeriy Selitskiy), changes Inkling window decode only. #608 adds Flash-Next loop execution and shared MoE/loop ops, plus loop-adapter converter work. The source inspection provides no direct speedup hypothesis for the existing dense Huihui artifact. The separate sync and Inkling checks remain open. |

The local final release tag `rtx4090-v0.1.9` resolves to `001f0a984ba6d29faeee1e2300d84de25d3ef719`. The production RC2 package identifies its source as `79397225e76ed97c31b220602d687e4cdc245e1d`. Both downloaded Windows archives matched their published SHA-256 files. The archive identities, all 84 roadmap commit links resolved locally with author and touched paths, and the artifact per-role formats and dimensions are recorded under `profiles/bench/rtx4090-qwen-roadmap-20261202/`.
