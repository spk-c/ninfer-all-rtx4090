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
