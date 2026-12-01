# RTX 4090 Qwen coding-agent replay across the WaveCut sync

The pre-sync fork control `a5a9733db` and repaired sync `a6854c9d9` ran native Windows CUDA 13.4.92 SM89 builds on the same GeForce RTX 4090 under WDDM, driver 621.40. The board used its existing 495 W limit. Both arms used the Huihui Qwen3.8-27B GSQ-RCO IQ3_S Vision DFlash2 artifact (SHA-256 `a410396311ccb27048008a7ccb8a38f91099f6f6a8e10d10bd8baed7248c046a`), RK4V4, FP16 GDN, C2, K5, n-gram width 15, prefill 1024, Vision overlay, original prefix cache with growing leases, and 1024 MiB KV headroom. The auto-sized physical KV pool was 305,280 tokens in both arms. The logical limit was 176,128; the longest measured prompt was 91,073 tokens. Both arms used their native built-in RTX 4090 profiles.

The [agentic runner](../../bench/agentic_ab/README.md) replayed public repository observations pinned to `a5a9733db`, seeds 42–44, at scale 0.30. It fed each arm its own streamed outputs. Thus each matched seed used the same tool observations, while later prompts and completion lengths could diverge. Agent turns used a 512-token cap with thinking enabled, temperature 1, top-p 0.95 and top-k 20. Side calls used their own budgets, including up to 8192 tokens for compaction. Each seed ran the candidate and then the control with fresh model startups. Repeats vary the scenario seed.

| Seed | Control / candidate work time (s) | Control / candidate median client TTFT (s) | Control / candidate client p95 TTFT (s) | Control / candidate tool calls |
| --- | ---: | ---: | ---: | ---: |
| 42 | 272.02 / 274.33 | 2.555 / 2.288 | 19.092 / 19.678 | 49 / 55 |
| 43 | 301.06 / 295.59 | 1.769 / 1.725 | 18.495 / 18.434 | 56 / 55 |
| 44 | 282.34 / 264.17 | 2.244 / 3.162 | 19.226 / 19.203 | 65 / 60 |

Each arm completed 54 requests per seed (324 completions across the six starts) with zero client failures. The validator checked the terminal SSE marker, finish reason, usage, complete tool call JSON, and output message hashes. This shortened workload covers appended turns, compaction, edited history and tool-result feedback. It did not issue deliberate disconnects because the earlier workload planner dropped the scheduled cancellation when shortening the loop. The replay simulates tool observations and does not score patches or pass@1.

| Metric across seeds | Control | Candidate | Per-seed relative change |
| --- | ---: | ---: | ---: |
| Mean server TTFT (s) | 5.2 | 5.3 | +1.6% to +6.5% |
| Mean server TTFT on continuing turns (s) | 3.64 | 3.96 | +5.4% to +12.7% |
| Server p90 TTFT (s) | 13.2 | 12.4 | −13.5% to −0.6% |
| Prefill rate on cache misses, 32K+ tokens (tok/s) | 2,901 | 2,893 | −1.5% to +0.5% |
| Output rate at each run's own batching (tok/s) | 176 | 177 | −1.8% to +3.9% |
| Output rate with one decoding request (tok/s) | 157 | 158 | −0.8% to +3.7% |
| Prompt tokens served from cache | 81.2% | 81.2% | −0.0 to +0.1 percentage points |
| Workload duration (s) | 285.14 | 278.03 | −6.4% to +0.8% |

For continuing turns, mean queue wait rose by 0.251, 0.210 and 0.338 seconds in seeds 42–44
respectively. Mean prefill time changed by +0.026, −0.019 and −0.004 seconds. Queue wait accounts
for most of the measured TTFT increase. These timings do not identify a scheduler regression
independently of the changed sampling trajectories and interleaving.

The full-duration one-second NVML samples for seeds 43 and 44 reached a board-wide 21,431 MiB and 82.3 °C. Seed 42 telemetry began during its first arm. The comparison has insufficient uninterrupted two-request decode windows for a steady C2 rate. Different generated text and shorter candidate completions in each seed limit interpretation of wall-time differences. The results show mixed latency effects and no basis for a production performance or settings change. Contexts above the actual measured prompts, isolated output-ID equivalence, and Inkling remain separate qualification cases.

## Fixed-token screen

The same two native builds ran three interleaved repetitions at C1 and C2. The screen used the same
input token slices from the local 176K corpus in each pair, temperature zero, prefix cache disabled
per request, and the same output budget with EOS ignored. C2 allowed concurrent prefills. Each
pair includes an excluded warm-up; the measured 8K request generated 128 tokens and the measured
32K request generated 512. All 36 matched lane pairs reproduced input and generated token hashes.
The sampled board peaks were 21,414 MiB on the control and 21,416 MiB on the candidate.

| C | Prefill / K | Prompt / output tokens | Median control / candidate wall time (s) | Paired candidate change, median (min to max) |
| ---: | --- | --- | --- | --- |
| 1 | 1024 / 5 | 8192 / 128 | 2.375 / 2.344 | 0.0% (−1.3 to 0.0%) |
| 1 | 1024 / 5 | 32768 / 512 | 10.015 / 10.031 | +0.3% (+0.2 to +1.3%) |
| 1 | 2048 / 7 | 8192 / 128 | 2.297 / 2.297 | 0.0% (0.0 to +4.1%) |
| 1 | 2048 / 7 | 32768 / 512 | 9.797 / 9.797 | 0.0% (−0.2 to +0.2%) |
| 2 | 1024 / 5 | 8192 / 128 | 4.656 / 4.656 | 0.0% (0.0 to +2.0%) |
| 2 | 1024 / 5 | 32768 / 512 | 20.094 / 20.078 | −0.1% (−0.5 to +0.7%) |
| 2 | 2048 / 7 | 8192 / 128 | 4.563 / 4.563 | 0.0% (0.0 to +0.3%) |
| 2 | 2048 / 7 | 32768 / 512 | 19.640 / 19.703 | +0.4% (−0.5 to +0.5%) |

The single +4.1% C1 8K sample is visible in the spread; the other two pairs in that cell
had equal measured wall time. These fixed-token results screen the integrated builds at each
configuration. They do not isolate the effect of draft width from prefill size.

A separate live C2 check disconnected a streaming 16K request during generation. Both builds
recorded the expected transport cancellation and served an 8K retry with the same 128 greedy
token IDs as before the disconnect. The retry's output hash also matched across the builds.

## Inkling 2 replay

The same exact native build pair ran seeds 42–44 against
`Inkling-2-Mini-GSQ-RCO-IQ3S-Vision-DFlash2-DSpark-ninfer-v3.ninfer` on the RTX 4090.
Both builds used the model family's default cache policy, C1, RK8V4, prefill 2048,
adaptive DSpark K3, and no n-gram drafts. The context and physical KV capacity were 176,128
tokens, with 100,715 tokens in the longest observed prompt. These are closed-loop,
repository-derived agent trajectories. The matched observations and seeds do not force
identical sampled assistant output.

| Seed | Control / candidate workload seconds | Candidate continuing TTFT | Candidate cold prefill rate at 32K+ | Control / candidate DSpark acceptance | Control / candidate output tokens |
| ---: | --- | ---: | ---: | --- | --- |
| 42 | 275.78 / 282.49 | −4.0% | +3.2% | 66.8% / 63.4% | 12,798 / 15,371 |
| 43 | 285.33 / 291.36 | +6.3% | +2.7% | 64.6% / 63.4% | 16,635 / 16,460 |
| 44 | 299.16 / 280.31 | −11.0% | +2.9% | 64.1% / 65.1% | 14,840 / 13,532 |

Each arm of each seed completed 58 streams with zero unexpected client failures. The
additional scheduled disconnect occurred before the first content token. All six matching
server records reported `cancelled` with zero completion tokens, and every retry completed.
The replay validates stream termination and tool-call JSON when emitted. It does not score
task completion or require every turn to emit a tool call.

Average TTFT on new long prompts fell 2.3–3.2% per seed and average continuing-turn
TTFT changed −11.0% to +6.3%. Mean cold 32K+ prefill increased from 6,147 to 6,323 tokens/s.
Wall time changed +2.4%, +2.1%, and −6.3%. Output length and draft acceptance varied
with each trajectory. Periodic engine decode-round statistics were unavailable for these
runs; per-request drafting counts supplied the reported acceptance. Board telemetry reached
17,594 MiB and 79.18 °C. These results establish a cold-prefill gain for this setup.
The variation in wall time and continuing-turn latency does not justify a default change.

The candidate ran first in all three Inkling pairs. A roughly four-second MSVC and
CPU-only headless browser smoke overlapped the tail of the candidate's seed 43.
The report retains that seed and its adverse latency result. The sample does not
isolate the effect of this incidental host activity.

## Near-limit Qwen fixed-token screen

The same native pair used C1, P1024, DFlash2 K5, RK4V4, FP16 GDN, and the original
prefix policy with caching disabled per measured request. Both arms took three
alternating repetitions at each length under the 176,128-token logical limit. All
nine matched output-ID hashes and input-ID hashes were exact.

| Prompt / output tokens | Median control / candidate wall time (s) | Paired candidate change, median (min to max) |
| --- | --- | --- |
| 65,536 / 512 | 21.000 / 21.031 | +0.08% (−0.74 to +0.15%) |
| 131,072 / 1024 | 49.875 / 49.938 | +0.10% (+0.03 to +0.16%) |
| 174,000 / 1024 | 72.281 / 72.250 | −0.04% (−0.26 to +0.15%) |

Peak board memory was 18,664 MiB on the control and 18,663 MiB on the candidate,
at peak temperatures of 80.95 and 80.87 °C, respectively. These timed samples
establish exact greedy outputs and small elapsed differences for these uncached
C1 prompts. The fixed corpus produced substantial n-gram reuse during generation
and does not qualify sampled reasoning throughput.

## Post-thinking sampling smoke

On the native Inkling candidate, explicit request sampling and equivalent
server defaults both passed natural and budget-forced closure over OpenAI
Chat Completions SSE. All four streams ended with a finish reason, usage, and
`[DONE]`. The two configurations produced identical reasoning text, answer
text, usage, and draft counts for each case.

Natural closure recorded 460 model thinking tokens, 463 fallback steps, and
42 DFlash2 rounds after sampling switched. The budget of eight recorded eight
model thinking tokens, 27 control tokens, nine fallback steps, and 210 DFlash2
rounds. The raw `/completion` control used no post-thinking sampler in either
server configuration and returned the same 96 greedy IDs. This is a protocol
and scheduling smoke on the sync candidate with DFlash2 K5 and RK8V4.
