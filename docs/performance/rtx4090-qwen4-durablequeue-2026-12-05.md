# Qwen4-35B-A3B on one RTX 4090: DurableQueue agentic coding case study

**Measured December 5, 2026. Observational real-world case study, not a controlled A/B experiment.**
Two independent Qwen Code 0.29.4 sessions implemented the same specification in separate
directories. Both used the same Heretic V2 UD-IQ4_XS model, with different expert residency.
The device run came first. Managed auto-memory was enabled; the second run explicitly
acknowledged prior knowledge of the first task from memory. Neither identical work nor
identical context is established. No evidence of source-code reuse was found in the
inspected records, but this was not a comprehensive reuse audit.

## Setup

- RTX 4090 24 GiB (SM89), Ryzen 9 9950X3D, 64 GB DDR5-6000, Windows 10.
- CUDA compiler 13.4.92, driver 621.47; local source build
  `2026-11-27.2+rtx4090-v0.1.13-30-g95ff7f846-dirty`.
  This is the qualified WaveCut integration development binary, **not** an exact v0.1.14 archive.
- Heretic V2 DenseOnly UD-IQ4_XS (21,957,185,792-byte native artifact), attached DFlash2 Q8_0,
  separate IQ4_NL Engram table in RAM. [Model card](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3).
- Vision disabled, one concurrent request, CUDA graphs, INT8 group-64 KV, 32,768 resident
  KV positions, 204,800 configured context, prefill chunk 1024, host prefix cache 4096 MiB.
- DFlash2 K6, minimum draft probability 0.6, context lookup n-gram 8 / draft width 7.
  Requested reasoning effort xhigh for ordinary coding requests; two requests per session
  requested none. Sampling was not locked to a matched seed.
- Device experts: `--expert-residency device`.
  Hybrid: `--expert-residency host --expert-cache-mib 13000 --expert-dma-share auto`.
  Other common server arguments:

~~~text
--model-id qwen4-35b-a3b --host 127.0.0.1 --port 8080 --device 0
--max-context 204800 --max-concurrency 1 --prefill-chunk 1024
--kv-dtype int8 --kv-resident 32768 --ngram-residency ram
--host-cache-mib 4096 --device-profile auto --spec dflash2
--draft-tokens 6 --draft-min-p 0.6 --cuda-graph
--default-max-tokens 16384 --default-reasoning-effort xhigh
--structured-output --lookup-ngram 8 --lookup-draft-tokens 7
~~~

## Observed session results

| Metric | GPU-resident experts | Hybrid CPU/GPU |
|---|---:|---:|
| Elapsed from first API request start to last request completion | 712.620 s (11m 53s) | 593.599 s (9m 54s) |
| Weighted decode | **334.65 tok/s** | 302.57 tok/s |
| Weighted computed prefill | 6,414.77 tok/s | **6,825.70 tok/s** |
| Output tokens (including thinking) | 150,932 | 115,878 |
| Thinking tokens | 65,719 | 41,363 |
| Completed requests | 155 | 71 |
| Parsed tool calls | 207 | 108 |
| Summed prompt tokens | 16,747,500 | 7,535,538 |
| Computed prefill tokens | 459,230 | 351,369 |
| Prefix-cache tokens | 16,288,270 | 7,184,169 |
| Prefix-cache hit ratio | 97.26% | 95.34% |
| Maximum actual prompt | 158,509 | 156,700 |
| Speculative accepted / proposed tokens | 103,193 / 291,832 (35.36%) | 78,836 / 225,710 (34.93%) |
| Context-lookup accepted / proposed tokens | 21,581 / 36,892 (58.50%) | 12,880 / 23,912 (53.86%) |
| Lookup rounds | 5,272 | 3,416 |
| Startup free VRAM | 724.3 MiB | 1,855.0 MiB |
| Engine recoveries | 0 | 0 |
| Non-stop-token completions | 0 | 0 |

Decode = summed completion tokens / summed request decode seconds (451.019 / 382.980 s).
Prefill = summed **computed** prefill tokens / summed prefill seconds (71.589 / 51.477 s);
cached tokens are excluded from that numerator. Prefix hit ratio = summed cached prompt
tokens / summed prompt tokens. Acceptance ratios are the raw server counters, including
the separately reported context-lookup counters; do not add them together.
Elapsed includes agent/tool gaps within the API session, not server startup or unlogged
client work. Both logs contain exactly one server instance and matching request-start and
request-done IDs. The device session had 10.6% higher observed decode throughput; hybrid
had 16.7% shorter observed elapsed time and generated 23.2% fewer tokens. These are
descriptive differences, **not causal speedups**. No lookup-disabled agent run was made.

[Sanitized per-request numeric evidence and summaries](rtx4090-qwen4-durablequeue-2026-12-05.json)
· [Export script](export-durablequeue.py). The JSON includes SHA-256 digests of the local
source logs, elapsed request completion offsets, numeric counters and finish reasons.
Original journals, user memory, prompt/response payloads, machine identifiers and local
paths are not published. Source-log digests are provenance, not publicly verifiable raw logs.

## Independent application assessment

Both generated implementations were re-tested by the evaluator with Python 3.11
(`python -B -m unittest discover -v`), without modifying their source. All self-authored
tests passed. A separate evaluator workload pre-enqueued 1,000 jobs, used eight workers
and the same handler (0.5 ms sleep, square the integer payload), and measured drain time.

| Application metric | GPU-resident run output | Hybrid run output |
|---|---:|---:|
| Python files | 25 | 21 |
| Physical Python lines (including tests) | 4,229 | 4,278 |
| Self-authored tests passed | 142/142 | 138/138 |
| Independent rerun time | 8.972 s | 21.923 s |
| Identical evaluator workload, drain time | 2.662 s | 4.193 s |
| Same workload, throughput | 375.59 jobs/s | 238.49 jobs/s |
| All 1,000 jobs completed exactly once in ordinary workload | yes | yes |
| Subjective reviewer score | 82/100 | 80/100 |

The original self-authored stress tests used different workloads and timing boundaries;
their raw rates (342.2 and 2,592.1 jobs/s) are not comparable. The evaluator's separate
workload was a single observation per implementation, not a repeated application benchmark.
It measured generated software, not GPU inference. Scores are informal reviewer ratings
using functionality (25), architecture (20), tests (20), concurrency (15), autonomous
debugging (10), and efficiency (10). They are not standardized coding benchmark scores.

Extra audit probes exposed flaws despite the passing suites:

| Probe | Device-generated implementation | Hybrid-generated implementation |
|---|---|---|
| Distinct IDs for separate worker pools | Failed | Passed |
| Reject stale completion after job reclaimed | Failed (colliding owners) | Failed (missing ownership check) |
| Reject renewal after lease expiry | Failed | Failed |
| Release connections when threads terminate | Failed (1 to 41 retained connections) | Failed (1 to 41) |
| Enforce max attempts when shutdown releases a claim | Not independently tested | Failed (attempt 2 with max 1) |

The two ownership-related device failures are linked; the original reviewer grouped them
as one defect. Neither implementation is production-ready. At-least-once delivery is
documented, but durable lease ownership and fencing need improvement.

## Task specification (reproduction)

Use the same prompt and a new empty isolated working directory for each run. The two
original prompts differed in the directory name and the second explicitly prohibited
inspection or reuse of the first implementation. Both requested roughly 15 minutes.

~~~text
You are a senior software engineer. Build a production-quality, persistent job queue
system from scratch. Create DurableQueue, a reliable SQLite-backed job queue,
REST API, concurrent workers, automatic retries, and crash recovery.

Python 3.11+, standard library only, Windows and Linux compatible, SQLite WAL,
thread-safe database operations, no external services or dependencies. Do not
modify files outside the project directory.

Persistent queue: unique IDs, JSON payloads, priority scheduling, delayed execution,
idempotency keys, cancellation, configurable maximum attempts, persistent history;
pending/running/completed/failed/cancelled states.

Worker pool: configurable threads, atomic claims, protection against concurrent
duplicate execution, expiring leases, heartbeats, abandoned-job recovery,
exponential backoff, graceful shutdown.

REST: POST /jobs, GET /jobs, GET /jobs/{id}, DELETE /jobs/{id},
POST /jobs/{id}/retry, GET /metrics, GET /health.
Pagination, filtering, validation, appropriate status codes, consistent JSON errors.

Metrics: state counts, completions/minute, mean execution duration, P50/P95/P99
latency, retries, active workers, expired leases.

CLI: start server, submit, inspect status, list, retry failed jobs, demo workload.

At least 35 meaningful automated tests: persistence, concurrent claims,
priority/delay, retries/backoff, recovery/expiry, idempotency, cancellation,
invalid requests, HTTP integration, graceful shutdown, metrics.
Stress test 1,000 jobs with eight workers; verify no loss/concurrent duplicate claims.
Document delivery guarantees and exactly-once limitations after crashes.

Modular architecture, type hints, structured logging, parameterized SQL,
transaction boundaries, error handling, complete implementation, README.
Work autonomously: plan, implement, run tests, diagnose and fix failures,
do not weaken/remove tests. Prioritize correctness. Report architecture,
features, files/LOC, actual tests, stress throughput, limitations, defects.
Begin now.
~~~

This is a faithful condensed specification, not a byte-identical transcription of
the original user prompts.

## Interpretation and follow-up

The device configuration sustained over 330 tok/s in one actual agentic session
with a peak prompt above 158K. Hybrid finished this specific task sooner with less
generated work and more startup VRAM headroom. The second session had persistent
memory available and explicitly recognized the first run; the first project was
visible in the parent directory. We cannot attribute differences in token count,
time, or code quality to expert placement. The comparison also does not isolate
context lookup. Both runs used lookup, with distinct acceptance rates.

A controlled follow-up should use isolated Qwen Code homes, disable managed auto
memory, hold prompt and sampling settings fixed, randomize or alternate ordering,
repeat each profile at least three times, and use a common external acceptance
suite and paired request replay. Report both end-to-end task outcomes and matched
inference throughput. Keep hybrid as the default until broader evidence supports
a change; GPU-resident experts remain an option for workloads with sufficient VRAM.
