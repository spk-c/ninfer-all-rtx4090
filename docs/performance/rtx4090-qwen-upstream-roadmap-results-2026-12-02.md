# RTX 4090 Huihui roadmap results

## Status on 2026-12-02

Qualification is in progress on `perf/rtx4090-qwen-roadmap` from fork master `001f0a984ba6d29faeee1e2300d84de25d3ef719`. The [upstream inventory](rtx4090-upstream-inventory-2026-12-02.md) records the fetched revisions and candidate decisions. The integrated changes so far affect the benchmark client and its tests.

| Item | Status | Evidence |
| --- | --- | --- |
| R00.1–2 | PASS | Read repository instructions and initial reports. Open PRs #73 and #75 checked. Created a separate worktree from fork master, leaving the original checkout and its uncommitted changes intact. |
| R01.1, R01.4 | RUNNING | Pinned launcher, artifact, executable and backend DLL hashes. The effective device profile was observed under the 8 and 12 GiB diagnostic configurations. The production physical cache capacity and full baseline remain open. |
| R01.2–3 | RUNNING | All four refs fetched and pinned. Wavecut delta and the two open fork PRs inspected. Semantic comparison of the other upstream candidates remains open. |
| R01.5 | BLOCKED for the full production profile | Two native RC2 starts could not pin the requested 24 GiB host cache with the current desktop load. Isolated 8 and 12 GiB starts succeeded. |
| R02.1 | PASS | Six existing PR #73 patches apply without conflict, local commit `a4c4913ea`. Original PR suite 15/15 passed. |
| R02.2, R02.4 | RUNNING | Native journal join passed on all 16 requests in the first scored replay. The SSE gap field was added afterward and needs a fresh live run. GPU power and VRAM over the full replay and matched multi-arm evidence remain open. |
| R02.3 | RUNNING | Read, review/edit/test and long-context edit/compact/edit fixtures implemented in `fea81be9e`, all three passed on the first diagnostic run at 8 GiB. Live Qwen Code coverage still uses the separate short workload. |
| R02.5 | RUNNING | The existing replay runner can alternate AB/BA per seed, records the actual arm order, and passed the matched-order test. Paired production baseline and the 15-minute replay gate remain open. |
| R03.1 | RUNNING | CMake target and K0/K5/K7 fixture driver in `3d6aec429`. The driver generated a byte-identical historical scheduler prompt and reproduced position 37 by re-reading the historical traces. The fresh native comparison is pending. |
| R03.4 | RUNNING | The first target compiled the corrected loading test object. A follow-up build targets the executable bundle, its staged dependencies and the native logprob probe. The GPU loading test is still pending. |
| R04.1 | RUNNING | Measured-range Nsight Systems traces at 8192+512 and 32768+512, split by offline prefill and decode NVTX windows. Serving cache-hit and long-context traces remain open. |
| R04.2 | RUNNING | Profiled one measured-range IQ3_S J128 kernel in Nsight Compute. Other variants, local memory and stall counters remain open. |
| R04.3 | RUNNING | The current v3 artifact directory enumerates all 1243 tensors and 1513 bindings. The live route and shape trace remains open. |
| R05.1 | REJECTED for integration | Existing activation-only PR #75. Prior 32K model wall benefit 0.80% and 128K prefill benefit 0.38%, with incomplete independent numerical and coding gates. New staging designs remain open. |
| R06.1, R07.3, R09.1, R10.1 | RUNNING | Scoped source and artifact findings recorded in the upstream inventory. Candidate qualification remains open. |
| R11.5 | RUNNING | 8 and 12 GiB feasibility data below. The matched cache sweep remains open. |
| R12.1 | RUNNING | RC2 archive contains neither DirectStorage DLL, and the runtime DLL has no `dstorage.dll` import. The flag appears in help with a build requirement. A restore measurement requires a build configured with `NINFER_DIRECTSTORAGE=ON`. |
| R18.1 | PASS | Verified eight newer commits at fetched Wavecut master, PRs #607 and #608. |
| R18.2–3 | RUNNING | Source scope established. Separate sync and compatibility checks remain open. |
| R19.1 | RUNNING | CUDA 13.4.92, native RC2 kernel DLL has 362 `sm_89` ELF device images. The PTX list starts with `sm_89`. Clean source build and compiler resource output remain open. |
| R23.1–4 | RUNNING | This report and the local diagnostics directory started. |

All unlisted roadmap IDs remain TODO. R23.5 remains open.

## Production baseline and startup failure

`C:/ninfer-all/Start-NInfer-RTX4090-Optimiert.ps1 -CheckOnly` reports RC2 from `79397225e76ed97c31b220602d687e4cdc245e1d`, a native CUDA 13.4.92 SM89 package. The server launcher SHA-256 is `e3a7525b6f3a161d35d27772561eff399cf6bbd6ddcf549e665fbe49ccfeebfc`. The artifact is `Huihui-Qwen3.8-27B-GSQ-RCO-IQ3S-Vision-DFlash2.ninfer`, 15,017,456,896 bytes, SHA-256 `a410396311ccb27048008a7ccb8a38f91099f6f6a8e10d10bd8baed7248c046a`. The installed client is Qwen Code 0.29.1. Historical release replays used 0.25.3.

Confirmed options include logical context 196608, automatic physical KV with 1024 MiB headroom, RK8V4, FP16 GDN, DFlash2 K7 and n-gram 24/min-match 12, P4096, C1, hybrid 24576 MiB, Vision overlay, xhigh and 16384 thinking budget. The driver is 621.40 on RTX 4090 under WDDM. The board power limit observed was 495 W, with 450 W listed as its default. The automatic profile selected `nvidia-geforce-rtx-4090-sm89` with 168 routing keys.

The two RC2 startup attempts stopped after pinning 16,383 and 20,479 MiB. The server reported 3,173 and 2,729 MiB available respectively when requesting the next 4,096 MiB block. The second attempt began with about 25.65 GiB available to Windows. A separate VM was running. Retest the original profile once the host has additional free physical RAM. Reuse the same launcher and local runner command, with a new repetition directory and GPU/host measurements around the run.

## Reduced-cache diagnostics

Same RC2 package and model, same launcher options apart from the isolated log, port and host-cache ceiling. Each run used an isolated Qwen Code 0.29.1 profile, one fixed read-only fixture and the existing scoring from the RC2 release. Both runs started with 227,008 physical KV tokens and completed six streaming requests, one tool call and two compactions. All three scored output hashes matched.

| Host cache | Correct | Wall s | Server s | Output tokens | Reused prompt tokens | Max prompt | Prefill tok/s | Decode tok/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 GiB | 3/3 | 54.542 | 50.133 | 4555 | 57150 | 38835 | 3206.33 | 238.88 |
| 12 GiB | 3/3 | 53.538 | 49.42 | 4383 | 57117 | 38807 | 3137.97 | 248.48 |

The 12 GiB sample took about 1.84% less wall time while emitting 172 fewer tokens. Prefill throughput was lower and decode throughput higher. Each ceiling has one sample, the execution order was fixed, and the 24 GiB reference failed startup. These observations establish feasibility for this short workload. The cache-size speed and quality gates are open.

### Published archives at the 8 GiB diagnostic ceiling

The four sessions used the same CLI hash, sanitized fixture, Qwen settings, effective launch arguments and 227,008 physical KV tokens. Each session produced six valid completed requests, one tool call, two compactions and three correct task answers.

| Executable | Correct | Wall s | Change vs RC2 | Output tokens | Prefill tok/s | Decode tok/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| RC2, launcher binary | 3/3 | 54.542 | — | 4555 | 3206.33 | 238.88 |
| v0.1.9, published `001f0a984` | 3/3 | 56.851 | +4.23% | 4827 | 3188.04 | 227.98 |
| Wavecut 2026-12-02.1, published `d5af4f38` | 3/3 | 53.409 | −2.08% | 4684 | 3252.95 | 252.56 |
| v0.1.8, installed | 3/3 | 53.110 | −2.62% | 5114 | 3468.72 | 255.78 |

The v0.1.9 session took longer and generated more tokens than RC2. The run order was fixed and each executable supplied one session. Exact input hashes would also change for later turns when earlier generated reasoning differs. Repetition and broader workloads are needed before attributing these deltas to an executable change. See `release-reference-diagnostic.json` for hashes and measured values.

### Tool-driven coding and compaction smoke

The new bounded Python fixture drives the Chat Completions stream directly. It scores exact file reads and arithmetic behavior after model-selected read, edit and test tool calls. The long task read an 86K-token public repository reference assembled at `001f0a984ba6d29faeee1e2300d84de25d3ef719`, completed one edit, generated a compaction summary, then made a second edit and retested both functions. Each edit is restricted to an integer return expression and evaluated against an independent oracle. The direct driver exercises server phases and tool-result reuse. The actual Qwen Code process and its automatic compaction remain a separate workload.

| Task | Result | Tool calls | Wall s |
| --- | --- | ---: | ---: |
| Read | PASS | 1 | 0.731 |
| Review, edit, test | PASS | 3 | 1.771 |
| Long edit, compaction, edit and test | PASS | 9 | 69.962 |

This was one RC2 run with 8 GiB hybrid cache, port 18189 and the production compute options. All 16 client requests had matching native journal completions. Maximum prompt was 86,655 tokens. The run produced 3,237 output tokens, including 2,205 model-thinking tokens. It computed 173,540 prefill tokens, reused 269,119, restored 240,799,744 host bytes and accepted 2,553 of 4,975 draft tokens. Across the 16 requests client TTFT was 0.101 s P50 and 27.546 s P95. The P95 is the slowest sample at this count. The first long tool-result prefill and subsequent compaction each took around 30 s. These are diagnostic samples without a matched comparison.

Raw logs and the pinned input digest are in `scored-rc2-8g/`. The revised telemetry join used the recorded monotonic request timestamps and server instance ID to reproduce these results. The first run predates SSE-gap logging. Python 3.11 syntax checks and the stream, scoring, telemetry, logprob reducer and serving tests passed 48/48, including the alternating run-order test.

## Measured-range traces

Nsight Systems 2026.5.1 captured one measured RC2 `ninfer_bench` repetition per shape after one warmup, with CUDA and NVTX tracing and CUDA Graph node events. Both ran at logical context 196608, RK8V4, K7/N24/min-match12, P4096 and FP16 GDN. This is the offline benchmark path with the same model and compute options. Serving and host cache are outside these traces.

The `cuda_gpu_kern_sum` output for 8192+512 contains 2,691.308 ms of summed kernel duration. The sum for `mul_mat_q` is 2,200.933 ms (81.78%). The biggest groups are IQ3_S at 803.329 ms, IQ3_XXS at 482.655 ms and IQ4_XS at 443.730 ms. The longest single row is the IQ3_S J128 FP32 output specialization with 252,253,713 ns across 80 calls. This prioritizes IQ3_S and IQ3_XXS for further inspection. The totals combine overlapping kernels and the measured repetition spans prompt and generation. They provide no critical-path or end-to-end speed measurement.

At 32768+512, `mul_mat_q` contributed 7,681.458 of 9,847.579 ms (78.00%) of summed kernel duration. IQ3_S contributed 2,787.891 ms, IQ3_XXS 1,671.718 ms and IQ4_XS 1,549.333 ms. The fourth-longest row was the prompt attention kernel `causal_attention_prompt_i8_fast_kernel` with 847,249,016 ns across 121 calls.

The local run directory contains `nsys-rc2-8192.json` and `nsys-rc2-32768.json` with their full benchmark commands, plus the corresponding CSVs from `nsys stats --report cuda_api_sum,cuda_gpu_kern_sum,cuda_gpu_mem_time_sum`.

The time union of CUDA kernels, copies and memsets was intersected with the exported NVTX phase windows. This counts overlapping GPU work once. The result measures elapsed time and activity in a single offline request, with no server queue wait or cache-restoration path.

| Input + output | Measured range, ms | Prefill elapsed / GPU active, ms | Decode elapsed / GPU active, ms |
| --- | ---: | ---: | ---: |
| 8192 + 512 | 2745.10 | 2067.14 / 2059.90 | 675.45 / 631.19 |
| 32768 + 512 | 9915.73 | 9166.22 / 9133.96 | 745.63 / 716.62 |

This repetitive workload spends most of its measured time in prefill while generating 512 tokens. Cache-hit coding traffic can spend a different proportion in decode. Local `nsys-phase-summary.py` reproduces the intersection from the two SQLite exports and writes the results in `nsys-phase-summary.json`.

Nsight Compute 2026.3.1 profiled one IQ3_S J128 launch from the 8192+512 benchmark, using `--profile-from-start 0 --kernel-name-base demangled --kernel-name 'regex:mul_mat_q.*ggml_type.*21.*128' --launch-count 1 --clock-control none --section SpeedOfLight --section LaunchStats --section Occupancy`. The details CSV identifies BF16 output and a 256-thread block. It reports 254 registers per thread, 57.86 kB of dynamic shared memory per block, a register limit of one block per SM and a shared-memory limit of one block per SM. Theoretical occupancy was 16.67%, achieved occupancy 16.64%, compute throughput 41.70%, memory throughput 45.74%, DRAM throughput 9.49% and L2 cache throughput 31.22%, as percentages of the respective peaks. This one launch motivates checking register and shared-memory pressure together. The eight replay passes and duration are profiler observations, and local-memory traffic and warp stalls still need measuring.

## Benchmark client verification

`py -3.11 -m py_compile bench/agentic_ab/runner.py tests/test_agentic_ab_stream.py` succeeded. The stream, serving load and serving corpus suites passed 37/37 at `8d81ffc41`. Live OpenAI Chat smoke used the RC2 server with 8 GiB on port 18189 and passed again on that revision. The short response passed with `finish_reason=stop` and usage, the scheduled disconnect hit the requested abort path, and the retry with the 14,402-token prompt completed with the expected answer and valid usage. The 1.1 s observed disconnect after a 100 ms timer includes server/client transport delay on this run. Continued tool-call assembly is covered by stream fixtures. GPU kernel timing and model speed were outside the benchmark-client change.

Local run directory `profiles/bench/rtx4090-qwen-roadmap-20261202/` contains the launcher JSON, hashes, GPU snapshots, startup logs, both scored replay traces and `stream-smoke.py`. Use `host-cache-diagnostic.json` for full diagnostic values. Historical RC2, including its single-sample 32K and 128K wall regressions, is documented in [RC2 release validation](rtx4090-v019-rc2-release-validation-2026-12-02.md).
