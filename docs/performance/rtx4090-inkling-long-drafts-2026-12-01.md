# RTX 4090 Inkling: long-context draft screen and build-equivalence diagnosis

2026-12-01, follow-up to [fork PR #74](https://github.com/spk-c/ninfer-all-rtx4090/pull/74). 21 successful fresh server starts, 34 measured requests, one intentionally retained rejected configuration. No production settings or runtime source changed. See [sanitized per-request evidence](rtx4090-inkling-long-drafts-2026-12-01.json) for model, executable, DLL and corpus hashes, timings and output-ID digests. Native RTX 4090, Windows/WDDM, CUDA 13.4.92, driver 621.40. Same Inkling GSQ-RCO IQ3_S target with both bundled drafters. All measured requests use greedy sampling, seed 42, C1, resident experts, 2048 MiB requested KV headroom and no cached prompt tokens. No production server was stopped. Maximum sampled board use across these successful starts: 17,258 MiB.

## T04: exact-build Inkling divergence isolated

Compared published v0.1.8 (71b5582b), exact pre-sync fork source a5a9733db and repaired sync candidate a6854c9d9. RK4V4, logical 65,536, P2048, 128 generated IDs. The input slices are repetition zero of the earlier native WDDM screen, same prompt token hashes. Tested each of three lengths with both plain decoding and DFlash2 K7 on all three builds (18 requests, six starts).

| Prompt IDs | Stable vs control | Control vs candidate | Plain vs DFlash2 within each build |
| ---: | --- | --- | --- |
| 8,192 | exact | exact | exact |
| 15,360 | exact | different | exact |
| 32,768 | exact | exact | exact |

The first different greedy token in the 15,360-input fixture is output position 5 (one-based): control 158366, candidate 154957. Two additional fresh starts with P1024 and this same 15,360-ID prompt reproduce each build's P2048 output exactly. Thus in this fixture the change is already present without drafting and survives changing the prefill chunk size. It was introduced between the tested pre-sync and candidate source/builds, not between stable and the tested pre-sync control. This is not a proof of which commit caused it, of an out-of-tolerance numerical error, or of lower task accuracy. The earlier WDDM screen's 72/96 cross-build differences remain an open qualification gate.

Relevant source candidates for a controlled bisect include #593 (525dfd526, split-K FP32 controller/router products replace cuBLAS SGEMM), #594 (c75fe6555, controller down products scale rows at load time), #595 (f809eadf9, per-warp controller normalization), #596 (7bdac7bd6, fused GGUF MoE activation quantization), and earlier router/shared-prompt changes. These are hypotheses from the actual source diff, not measured attribution. Next step: isolate the first divergent token with a native exact-input logits/reference test, quantify top-token margin and logit deviation, bisect the relevant merges with matching isolated runtime/kernel DLLs. The /completion API explicitly refuses nonzero n_probs, so do not claim a top-logprob result from this fixture. Keep #74 draft.

## T06: 64K / 128K feasibility screen

Candidate a6854c9d9, RK8V4, C1, P2048, logical 131,072. Each listed cell is one measured uncached prompt (same prompt within each length) and 512 generated IDs after a distinct excluded 1K/32-output warmup. Fresh starts for each drafter/width; DSpark K3 64K and 128K ran serially in the same start. The 128K follow-up used 128,000 input IDs to leave output room. Do not treat this as repeated or sampled agent-workload qualification.

| Drafter | 65,536 input: decode tok/s | 65,536 wall s | 128,000 input: decode tok/s | 128,000 wall s |
| --- | ---: | ---: | ---: | ---: |
| None | 129.10 | 14.000 | — | — |
| Context lookup 3 | 221.39 | 12.390 | — | — |
| DSpark K3 | 255.93 | 12.109 | 162.86 | 26.562 |
| DSpark K5 | 262.55 | 12.078 | 138.39 | 27.032 |
| DSpark K7 | 254.72 | 12.156 | — | — |
| DFlash2 K3 | 250.22 | 12.187 | — | — |
| DFlash2 K5 | 256.46 | 12.125 | — | — |
| DFlash2 K7 | 277.54 | 11.969 | 130.09 | 27.282 |

All eight 64K configurations produce the same 512 IDs as plain decoding. All three 128K configurations produce the same 512 IDs as each other; no plain 128K reference was run in this screen. At 64K DFlash2 K7 doubles decode throughput versus plain and reduces request wall time by 14.5%; its wall advantage versus DSpark K5 is only 0.9%. At 128K DSpark K3 leads this single comparison; larger draft widths have lower acceptance and do not consistently help. Draft acceptance DSpark K3 296/643, K5 316/969, DFlash2 K7 318/1345 at 128K. Retain the current DSpark default; repeat on diverse seeds and realistic agent replay, including actual task success and warm-prefix requests. No universal speed claim.

One configuration (DSpark + --ngram-draft-tokens 15) was rejected at startup. This is expected: Inkling has context lookup (--lookup-ngram) rather than the Qwen-style n-gram copy proposal mechanism. The native source also reports that DFlash2's n-gram copy proposal setting is unavailable for Inkling. Context lookup 3 with --spec none completed and produced exact IDs. Do not transfer Qwen's ngram15 tuning blindly.

## T07: LoopCD-Hidden functional smoke

Candidate, RK8V4, C1, logical 65,536, P2048, same 8,192-ID prompt and 256-output budget as the previous pilot. Three fresh starts.

| Config | Decode tok/s | Wall s | Greedy output |
| --- | ---: | ---: | --- |
| Omega 0, plain | 147.90 | 2.813 | exact match with earlier no-omega plain pilot |
| Omega 0.3, plain | 146.67 | 2.828 | changes as designed |
| Omega 0.3, DSpark K5 | 320.84 | 1.906 | exact match with omega 0.3 plain |

This verifies basic option behavior and speculative exactness on one fixture. LoopCD intentionally changes target outputs. No measured coding-task accuracy improvement, no adaptive LoopCD-Logits validation, and no default change.

## T08: upstream dependency

Upstream PR #487 remains open, draft, unmerged and reports mergeable=false at inspected head 07da430a96eb8ed92fdafb1d1722bcbc04573674. Do not merge it into the sync branch: the changing Inkling source and unresolved exactness require a separate experimental rebase and isolation tests. No paged-pool test was performed today.

## Handoff

Local diagnostic runner: C:/coding/ninfer-codex-deps/roadmap-inkling-next.py; reducer: roadmap-inkling-next-reduce.py. Raw server logs and results in roadmap-inkling-correctness-v2, roadmap-inkling-prefill-check, roadmap-inkling-long-drafts, roadmap-inkling-long-drafts-128k, roadmap-inkling-loop-smoke. Model and binary provenance rehashed against earlier evidence. Draft #74 remains unmerged; the runtime binaries, stable release and launchers are unchanged. T06 expanded feasibility and T07 functional smoke are partial milestones, not full roadmap task completion.
