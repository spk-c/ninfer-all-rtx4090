# RTX 4090 roadmap follow-up: native telemetry, profiling, and Inkling draft pilot

Date: 2026-12-01. Follow-up to the WaveCut sync in draft [fork PR #74](https://github.com/spk-c/ninfer-all-rtx4090/pull/74). Runtime candidate remains `a6854c9d9`; this follow-up changes documentation and adds sanitized benchmark evidence, not the runtime or production configuration.

## T02/T03: expanded fixed-token and profiling review

The previously collected P4096 data were reduced again using the original strict prompt/output hash matcher. All 12 paired groups (18 lanes) have equal input/output hashes; each group generated 512 tokens per lane.

| C | Prompt | Control / candidate median wall (s) | Median paired change |
| ---: | ---: | ---: | ---: |
| 1 | 32,768 | 9.735 / 9.750 | +0.15% |
| 1 | 65,536 | 20.453 / 20.469 | +0.61% |
| 2 | 32,768 | 19.547 / 19.688 | +0.72% |
| 2 | 65,536 | 41.016 / 40.953 | -0.15% |

One additional C1 feasibility pair at logical context 196,608 with 195,000 input IDs and 1,024 output IDs was exact: 83.578 / 83.515 s. This is not a repeated near-limit qualification.

Existing Nsight Systems measured-range traces for Qwen 32K + 512 output, RK4V4, DFlash2 K5, P1024, native SM89:

| Quantity | Control | Candidate |
| --- | ---: | ---: |
| Kernel instances | 95,245 | 95,245 |
| Sum of GPU kernel durations (ms) | 9,860.202 | 9,870.808 |
| `mul_mat_q` sum (ms) | 7,560.292 | 7,571.503 |
| `mul_mat_q` share of kernel-duration sum | 76.67% | 76.71% |
| Prompt causal attention sum (ms) | 956.647 | 956.143 |

Both traces have 34,945 cudaLaunchKernel calls, 6,716 cudaLaunchKernelExC calls and 34 cudaGraphLaunch calls. These are aggregate durations, not critical-path or end-to-end wall shares. The single profiled run cannot establish a small speed difference. Identical route/launch counts and nearly unchanged dominant kernels favor investigating the real SM89 quantized matrix path and request queue timing instead of unconditionally porting SM90-specific graph routes.

## T04: review of native Windows slow-state screen

Existing device-resident Inkling runs compare the published v0.1.8 runtime (71b5582b), not fork control a5a9733db, against a6854c9d9. Same target artifact, RK4V4, DFlash2 K7, C1, P2048, logical 65,536, 128 generated IDs. Sixteen uncached requests per prompt size and headroom/build (192 requests total). Median prefill tokens/s:

| Headroom | Prompt | Stable | Candidate |
| ---: | ---: | ---: | ---: |
| 1,024 MiB | 8,192 | 7,246.8 | 7,503.0 |
| 1,024 MiB | 15,360 | 7,236.0 | 7,477.8 |
| 1,024 MiB | 32,768 | 6,975.8 | 7,206.0 |
| 2,048 MiB | 8,192 | 7,226.7 | 7,493.5 |
| 2,048 MiB | 15,360 | 7,209.5 | 7,464.8 |
| 2,048 MiB | 32,768 | 6,961.3 | 7,190.7 |

No sustained slow state comparable to upstream issue #500 is demonstrated in this native screen. Within each build the headroom arms reproduce all 48 output hashes. Between the two builds, **36 of 48 matched outputs differ at each headroom** (9/16 at 8K, 14/16 at 15K, 13/16 at 32K); input hashes all match. Thus the 72/96 cross-build mismatches are reproducible across headroom arms. They cannot be attributed to changing headroom, and speed alone does not qualify output quality. Do not equate different token hashes with proven quality loss or infer the responsible commit. Isolate the difference with spec none and then K7 on exact fork-control/candidate and published stable/candidate, checking target logits/first divergent token. No default changes.

Sampled process shared usage peaks at 8,270 MiB in all four arms; this Windows performance counter includes host allocations and does not prove VRAM eviction. No ETW paging attribution or display-load stress was conducted. The short isolated host-expert screen completed three 8K requests in each of default eager, explicit eager, opt-in graphs (median 4.438, 4.422, 4.375 s respectively); output hashes matched across all three settings. This does not establish graph safety or resolve the other users' hangs. Keep upstream eager default and the conservative graph reserve.

## T05: telemetry restart false assertion

The original four native Qwen/Inkling C2/C4 trials ended with a harness assertion because they required computed_prefill_tokens == 0 at ready state after restarting. Both models run internal warm-up before the server becomes ready. This is not evidence of a server counter reset defect.

Read-only audit of all original saved sample streams and request journals confirmed:
- Startup/restart counters are exactly equal within each case (Qwen 53 prefill and 3 committed decode tokens; Inkling 16 prefill and 4 committed decode tokens). Request history is empty on both startups; running and waiting are zero. Two distinct server_instance_ids; all five completed request records belong to the first instance.
- All sampled occupancy and Prometheus token gauges are nonnegative and below capacity; nonzero occupancy is observed in all cases. Peak stats tokens: Qwen C2 131,328; Qwen C4 131,584; Inkling C2 82,101; Inkling C4 106,870. Queue wait count reaches one in all four. Samples are from consecutive separate HTTP requests, so their instantaneous gauges need not match exactly.
- C2 repeat of the 8,192-token prompt reuses 8,191 tokens for Qwen and 7,936 for Inkling; greedy output hashes match the respective cold request.
- A separate local copy of the test harness now compares full startup counters across restarts, checks empty history/idle request counts, verifies distinct instance IDs, nonempty expected workload history and positive work since startup. It does not modify the runtime. Two fresh shortened native smoke tests passed end-to-end: Qwen C2 with 8K lanes (46 occupancy samples) and Inkling C4 with 4K lanes (23 samples). Original long samples remain unchanged and audit successfully.
- The API's in-process history resets on restart; the external JSONL journal preserves old instance records. Do not claim that all monitor-side persistence or a >120 s watchdog/fairness scenario has been validated.

## T06: same-artifact native draft pilot

New measured pilot on RTX 4090, Windows/WDDM, CUDA 13.4.92, driver 621.40. Candidate runtime a6854c9d9; same Inkling-2-Mini-GSQ-RCO-IQ3S-Vision-DFlash2-DSpark artifact for all arms, RK8V4, C1, logical 65,536, P2048, device experts, 2,048 MiB requested KV headroom, n-gram disabled, temperature zero. Both drafter paths confirmed by startup logs. For each of three repetitions, three fresh starts with varied order (none/DSpark/DFlash2, DFlash2/DSpark/none, DSpark/none/DFlash2), excluded 1K warm-up, matched 8K and 32K prompts, 256 output IDs each, no prefix reuse. All 18 measured requests completed, and each of the six input groups has identical output hashes across all three arms. Re-verified executable and model SHA-256 against earlier manifest; current runtime and kernel DLL hashes recorded in the [sanitized per-request evidence](rtx4090-inkling-drafter-pilot-2026-12-01.json).

| Prompt | Drafter | Median decode tok/s (range) | Median prefill tok/s | Median wall s | Accepted draft tokens |
| ---: | --- | ---: | ---: | ---: | ---: |
| 8,192 | None | 150.91 (136.81-151.12) | 7,204.60 | 2.828 | — |
| 8,192 | DSpark K5 | 290.99 (283.38-328.87) | 6,895.63 | 1.968 | 66.86% |
| 8,192 | DFlash2 K5 | 312.49 (270.24-322.76) | 6,552.15 | 2.063 | 68.52% |
| 32,768 | None | 134.62 (125.30-142.17) | 7,068.01 | 6.547 | — |
| 32,768 | DSpark K5 | 268.10 (266.87-298.96) | 6,843.32 | 5.765 | 63.14% |
| 32,768 | DFlash2 K5 | 210.37 (203.19-296.36) | 6,243.75 | 6.187 | 52.77% |

Acceptance is total accepted / proposed for the three repetitions. Sampled board peaks were 15,451/16,559/16,401 MiB for none/DSpark/DFlash2. DSpark has ~27.4% higher median decode and ~6.8% lower median wall time than DFlash2 at 32K; DFlash2 has higher median decode at 8K, but DSpark shorter median total time. The timing spreads and prompt-dependent acceptance matter. This pilot verifies exact greedy output on this candidate only; it does not resolve the stable-to-candidate RK4V4 discrepancy above. It is not a coding-quality benchmark and does not qualify a production default. Next test K3/K7, 64K/128K, n-gram and longer outputs, then matched agent replays; keep DSpark default for now.

## Release disposition

T03 initial route/profile review and expanded screen, T04 initial native screen, T05 initial live contract, T06 initial pilot now have evidence. They are not blanket completion of the full roadmap. Draft #74 remains unmerged; the three inherited Qwen hybrid failures, cross-build Inkling greedy difference, unqualified full release suite and broader performance/quality gates remain open. No source default, existing stable release, graph allowance or production launcher was changed.

## SM89 IQ3 activation-only staging: final disposition (2026-12-03)

- [x] Investigate and benchmark the activation-only `cp.async` prototype on the native RTX 4090 using the actual Huihui Qwen3.8 launcher profile.
- [x] Record the outcome as **rejected for production**, not an implemented optimization: +0.89% median 32K prefill, 0.80% median 32K wall-time reduction, +0.38% single-pair 128K prefill, no meaningful decode gain; below the 5% model-level gate. Additional shared memory and incomplete numerical/build/graph qualification do not justify merging the experimental path.
- [x] Archive the [report](rtx4090-huihui-iq3-activation-2026-12-01.md) and [raw benchmark evidence](rtx4090-huihui-iq3-activation-2026-12-01.json); retain the implementation on the original experiment branch ([PR #75](https://github.com/spk-c/ninfer-all-rtx4090/pull/75), commit `b33a6a197a0d21963efe165934096316b27e66b2`). This experiment is not a release blocker. No production changes or further qualification are planned for this rejected approach.

This disposition applies only to the IQ3 activation staging experiment; it does not change any other roadmap or release gate.
