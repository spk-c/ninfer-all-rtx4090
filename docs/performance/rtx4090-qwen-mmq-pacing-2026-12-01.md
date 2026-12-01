# RTX 4090 Qwen MMQ route screen and interactive prefill pacing

2026-12-01; continuation of the native Windows SM89 roadmap in [fork PR #74](https://github.com/spk-c/ninfer-all-rtx4090/pull/74). Exact candidate runtime a6854c9d9, Huihui Qwen3.8-27B GSQ-RCO IQ3_S Vision DFlash2, CUDA 13.4.92, driver 621.40. The production server, launcher, runtime code and stable release were not changed. [Machine-readable evidence](rtx4090-qwen-mmq-pacing-2026-12-01.json) contains model/binary/corpus hashes and the measured requests.

## T03: identify actual MMQ hotspots

Re-reduced the existing candidate Nsight Systems measured-range 32,768-input/512-output trace (P1024, RK4V4, DFlash2 K5, ngram15, FP16 GDN). The summed duration of all GPU kernels is 9,870.808 ms; 7,571.503 ms (76.71%) is in mul_mat_q. Aggregated by the actual ggml_type enum in this revision:

| Format | Sum kernel time (ms) | Share of all summed kernel duration |
| --- | ---: | ---: |
| IQ3_S | 2738.636 | 27.74% |
| IQ3_XXS | 1645.755 | 16.67% |
| IQ4_XS | 1516.664 | 15.37% |
| Q4_K | 486.479 | 4.93% |
| IQ2_S | 452.004 | 4.58% |
| Q2_K | 340.442 | 3.45% |
| IQ2_XS | 280.609 | 2.84% |
| IQ2_XXS | 110.914 | 1.12% |

The J=128 variants dominate. These are aggregate kernel times, not critical-path or wall-time shares. The existing cp.async raw-weight staging loop supports only particular formats with whole aligned 4/8/16-byte copies. IQ3_S (110 bytes/256 values), IQ3_XXS (98), IQ2_S (82), IQ2_XS (74) and IQ2_XXS (66) do not satisfy that per-block alignment. Do not add them to the supported-format switch without implementing a safe tail/alignment strategy. IQ3_S plus IQ3_XXS alone account for 44.42 percentage points of the summed kernel time. A future focused experiment could stage only the already-aligned activation tile asynchronously while retaining the existing weight loader, or explicitly support padded raw staging; this requires an isolated SM89 kernel implementation, independent numerical oracle, shared-memory/occupancy checks, alignment/tail tests and model-level A/B. It has not been implemented or measured in this round.

### Existing route/flag screen

One fresh candidate server start per arm; C1, logical 176,128, RK4V4, FP16 GDN, DFlash2 K5, ngram15/min-match12, original prefix cache (per-request caching disabled), Vision overlay, auto KV with 1024 MiB headroom. Same 32,768 input IDs and 512 forced output tokens (ignore EOS), excluded distinct warmup, temperature zero, seed 42. Every input and output hash matches.

| Arm | Prefill tok/s | Decode tok/s | Wall s |
| --- | ---: | ---: | ---: |
| P1024 | 3658.29 | 580.48 | 9.859 |
| P2048 | 3757.20 | 576.48 | 9.625 |
| P4096 | 3764.53 | 576.67 | 9.625 |
| P2048 + --prefill-cublas | 3752.38 | 577.27 | 9.640 |
| P2048 + NINFER_LINEAR_ROUTES=unified | 3739.68 | 575.49 | 9.657 |
| P2048 + NINFER_PROMPT_SPLITS=0 | 3742.31 | 576.00 | 9.672 |
| P2048 + NINFER_GDN_TWO_STAGE=0 | 3660.10 | 575.36 | 9.875 |

P2048 reduces single-request wall time by 2.37% versus P1024 on this one fixture; P4096 does not improve it further. The route overrides do not help on this artifact/fixture. The synthetic corpus is repetitive and decode rate here is not representative of agentic reasoning. Single starts and fixed order: no default change, no measured kernel implementation speedup.

## T05: isolate interactive scheduler pacing

The previous closed-loop Qwen replay showed continuing-turn TTFT increases dominated by queue wait, with changed sampling trajectories confounding causality. This fixed-output C2 screen instead measures one stream while a second request prefills: stream A has 8,192 input IDs and 1,024 output IDs; send B (32,768 input / 256 output) after the first observed A chunk. Both uncached, seed 42, greedy, DFlash2 K5, same configuration as above, one fresh start per arm. Three matched input slices (rep offsets 0,137,274), sequential P2048 with budget unset vs P2048 with 250 ms budget, order AB/BA/AB. Each pair has identical output IDs for both lanes. Terminal SSE event, input counts, output budget, zero reused tokens and actual overlap checked.

| Rep | Max A gap unpaced / paced (ms) | Makespan unpaced / paced (s) | Paired makespan change | A wall change | B TTFT change |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 516 / 250 | 12.859 / 12.891 | +0.25% | -2.00% | +0.45% |
| 1 | 515 / 250 | 12.828 / 12.859 | +0.24% | +9.84% | +0.61% |
| 2 | 547 / 266 | 14.750 / 14.969 | +1.48% | +4.81% | +1.65% |

Median of the largest observed A gaps: 516 to 250 ms (-51.55%). Median paired makespan increase +0.25%, worst +1.48%; A can finish later and B's TTFT rises slightly. These are intervals between received SSE content chunks, not individual token latencies, and 250 ms is a scheduler target, not a hard cap. Original script used Windows monotonic timestamps (coarser than perf_counter). It is a short streaming test with one prefill beside one decoding lane, not proof for all concurrent tasks or production agent replay.

Additional same-input rep0 pilot: P1024+concurrent-prefill max gap 344 ms / makespan 13.094 s; P2048+concurrent-prefill max gap 516 ms / makespan 12.829 s. A new parameterized benchmark using perf_counter also tested P2048+concurrent-prefill+250 ms budget: max gap 254.146 ms / makespan 12.849 s. All rep0 output hashes match across all five configurations. This final combined arm is a single feasibility run, not a three-pair qualification; the validated three-pair comparison had concurrent-prefill disabled in both arms. No runtime source change.

**Candidate-only interactive test profile:** use `--prefill-chunk 2048 --prefill-stall-budget-ms 250` with C2, keep K5 and existing cache settings. Preserve the current production launcher and default. Test the combined concurrent-prefill arm separately if production uses it. Continue longer replay and latency/throughput characterization before changing defaults.

Reproducible runner: [bench/agentic_ab/prefill_overlap.py](../../bench/agentic_ab/prefill_overlap.py). It accepts explicit candidate executable, model, public/sanitized token-ID corpus, output directory, arm and repetition, refuses an occupied GPU/port or existing result filenames, and stops only the process it started. Python compile and live combined-arm smoke passed. Requires Windows and an idle single GPU. Raw logs remain on the host.

## T06: short public-source code-review draft screen

Three fixed user messages requesting review of public source from revision a6854c9d9 (ggml_bridge_mmq.cuh, a prefill-centered engine_core.h slice, text_completion.cpp). Each prompt is 6,914 / 11,562 / 6,772 tokens respectively. C1, P2048, same model and remaining settings as route screen; temperature zero, seed 42, max_tokens 768. Three starts, three requests per start, no tool execution. All nine completed at length limit with all 768 tokens in reasoning; no final code review was scored. Output message hashes differ among widths in all three tasks. Same input hashes and output counts, but different reasoning trajectories confound speed comparisons.

| Drafter | Sum request wall s | Aggregate decode tok/s (2304 / sum decode seconds) | Accepted / drafted |
| --- | ---: | ---: | ---: |
| K5 | 20.844 | 160.83 | 1527 / 4018 |
| K7 | 20.922 | 159.78 | 1594 / 5035 |
| K7 adaptive | 20.750 | 161.97 | 1525 / 3506 |

K7 and adaptive K7 provide no material overall advantage on these tasks. The adaptive arm has fewer proposed tokens, but the result is below the proposed 5% gain threshold; no correctness or quality superiority. Keep fixed K5 as the current experimental baseline. Next use completed, scored tasks and repeated interleaved full replay, not capped reasoning alone.

## Disposition

19 fresh successful server starts: seven route-screen starts, nine overlap-screen starts, and three code-review starts (34 measured requests: 7+18+9). No production runtime changes. The scheduler result is a tested configuration-level responsiveness improvement, not a new speedup of the MMQ kernels. The potential IQ3 asynchronous path remains research; do not merge speculative changes. PR #74 remains draft due to earlier correctness and full release-validation gates. Local raw data and runners remain under C:/coding/ninfer-codex-deps/roadmap-qwen-tuning, roadmap-qwen-overlap, roadmap-qwen-overlap-reusable, and roadmap-qwen-draft-real.
