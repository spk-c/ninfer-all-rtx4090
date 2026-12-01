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
