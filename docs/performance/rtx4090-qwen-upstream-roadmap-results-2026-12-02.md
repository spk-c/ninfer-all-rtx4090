# RTX 4090 Huihui roadmap results

## Status on 2026-12-02

Qualification is in progress on `perf/rtx4090-qwen-roadmap` from fork master `001f0a984ba6d29faeee1e2300d84de25d3ef719`. The [upstream inventory](rtx4090-upstream-inventory-2026-12-02.md) records the fetched revisions and candidate decisions. The integrated changes so far affect the benchmark client and its tests.

| Item | Status | Evidence |
| --- | --- | --- |
| R00.1–2 | PASS | Read repository instructions and initial reports. Open PRs #73 and #75 checked. Created a separate worktree from fork master, leaving the original checkout and its uncommitted changes intact. |
| R01.1, R01.4 | RUNNING | Pinned launcher, artifact, executable and backend DLL hashes. The effective device profile was observed under the 8 and 12 GiB diagnostic configurations. The production physical cache capacity and full baseline remain open. |
| R01.2–3 | RUNNING | All four refs fetched and pinned. Wavecut delta and the two open fork PRs inspected. Semantic comparison of the other upstream candidates remains open. |
| R01.5 | BLOCKED for the full production profile | Three native RC2 starts could not pin the requested 24 GiB host cache. The third, a readiness-only retry during the CPU build, stopped 175 MiB short of the last pin request. Isolated 8 and 12 GiB starts succeeded. |
| R02.1 | PASS | Six existing PR #73 patches apply without conflict, local commit `a4c4913ea`. Original PR suite 15/15 passed. |
| R02.2, R02.4 | RUNNING | Native journal join passed on all 16 requests in the first scored replay. A later four-request live smoke checked the SSE gap field. GPU power and VRAM over the full replay and matched multi-arm evidence remain open. |
| R02.3 | RUNNING | Read, review/edit/test and long-context edit/compact/edit fixtures implemented in `fea81be9e`, all three passed on the first diagnostic run at 8 GiB. Live Qwen Code coverage still uses the separate short workload. |
| R02.5 | RUNNING | The existing replay runner can alternate AB/BA per seed, records the actual arm order, and passed the matched-order test. Paired production baseline and the 15-minute replay gate remain open. |
| R03.1 | RUNNING | CMake target and K0/K5/K7 fixture driver in `3d6aec429`. The driver generated a byte-identical historical scheduler prompt and reproduced position 37 by re-reading the historical traces. The fresh native comparison is pending. |
| R03.2 | RUNNING | One packaged RC2 run with matched logical/physical context passed the target-argmax, accepted-prefix and published-token audit. Layer localization and the two historical prompt differences remain open. |
| R03.3 | RUNNING | Optional C2/C4 exact-suffix fixture and graph/eager selection added in `be0670164`. Both affected native translation units passed MSVC syntax checking. GPU execution, broader Vision/cancel/exception coverage and independent oracle checks remain open. |
| R03.4 | PASS on current branch | Clean native MSVC/CUDA SM89 build of the test bundle and greedy probe returned zero. The rebuilt loader test passed using the explicit Huihui artifact, DFlash2 and Vision. |
| R04.1 | RUNNING | Measured-range Nsight Systems traces at 8192+512 and 32768+512, split by offline prefill and decode NVTX windows. Serving cache-hit and long-context traces remain open. |
| R04.2 | RUNNING | Profiled one measured-range IQ3_S J128 kernel in Nsight Compute. Other variants, local memory and stall counters remain open. |
| R04.3 | RUNNING | The current v3 artifact directory enumerates all 1243 tensors and 1513 bindings. The live route and shape trace remains open. |
| R05.1 | REJECTED for integration | Existing activation-only PR #75. Prior 32K model wall benefit 0.80% and 128K prefill benefit 0.38%, with incomplete independent numerical and coding gates. New staging designs remain open. |
| R05.3, R07.2 | RUNNING | Rejected generic J64 and generic J64 with a register cap as replacements for current J128. One exact IQ3_XXS shape and width remains a research candidate after three local screens. |
| R06.1, R07.3, R09.1, R10.1 | RUNNING | Scoped source and artifact findings recorded in the upstream inventory. Candidate qualification remains open. |
| R11.5 | RUNNING | 8 and 12 GiB feasibility data below. The matched cache sweep remains open. |
| R12.1 | RUNNING | RC2 archive contains neither DirectStorage DLL, and the runtime DLL has no `dstorage.dll` import. The flag appears in help with a build requirement. A restore measurement requires a build configured with `NINFER_DIRECTSTORAGE=ON`. |
| R16.3, R17.1, R17.5 | RUNNING | Live Chat, Responses and Anthropic compatibility, exact Unicode tool arguments and versioned health checked. Request journals show the effective 16384 thinking cap and no client-supplied reasoning effort in the tested Qwen Code 0.29.1 session. Further parser/transport and reasoning qualification remain open. |
| R18.1 | PASS | Verified eight newer commits at fetched Wavecut master, PRs #607 and #608. |
| R18.2–3 | RUNNING | Created isolated sync `52f6e202f` in worktree `C:/coding/ninfer-all-wavecut-qualification`. Common converter tests passed 57/57 on both bases and 23 targeted Flash-Next/adapter tests passed in the merged checkout. Native and Inkling real-model qualification remain open. |
| R19.1 | RUNNING | CUDA 13.4.92, native RC2 kernel DLL has 362 `sm_89` ELF device images. Clean MSVC/CUDA SM89 test/probe targets passed. Full portable packaging and cross-platform validation remain open. |
| R23.1–4 | RUNNING | This report and the local diagnostics directory started. |

All unlisted roadmap IDs remain TODO. R23.5 remains open.

## Production baseline and startup failure

`C:/ninfer-all/Start-NInfer-RTX4090-Optimiert.ps1 -CheckOnly` reports RC2 from `79397225e76ed97c31b220602d687e4cdc245e1d`, a native CUDA 13.4.92 SM89 package. The server launcher SHA-256 is `e3a7525b6f3a161d35d27772561eff399cf6bbd6ddcf549e665fbe49ccfeebfc`. The artifact is `Huihui-Qwen3.8-27B-GSQ-RCO-IQ3S-Vision-DFlash2.ninfer`, 15,017,456,896 bytes, SHA-256 `a410396311ccb27048008a7ccb8a38f91099f6f6a8e10d10bd8baed7248c046a`. The installed client is Qwen Code 0.29.1. Historical release replays used 0.25.3.

Confirmed options include logical context 196608, automatic physical KV with 1024 MiB headroom, RK8V4, FP16 GDN, DFlash2 K7 and n-gram 24/min-match 12, P4096, C1, hybrid 24576 MiB, Vision overlay, xhigh and 16384 thinking budget. The driver is 621.40 on RTX 4090 under WDDM. The board power limit observed was 495 W, with 450 W listed as its default. The automatic profile selected `nvidia-geforce-rtx-4090-sm89` with 168 routing keys.

The first two RC2 startup attempts stopped after pinning 16,383 and 20,479 MiB. The server reported 3,173 and 2,729 MiB available respectively when requesting the next 4,096 MiB block. The second attempt began with about 25.65 GiB available to Windows. A separate VM was running. The third attempt began with about 27.36 GiB available during the native CPU build. It stopped after pinning 20,479 MiB with 3,921 MiB available for the last 4,096 MiB block. Its isolated launcher/readiness logs are under `rc2-host24g-startup-with-build/`. Retest the original profile after the build with additional free RAM, using the same launch arguments and new GPU/host measurements.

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

### IQ3 tile and register-bound screens

The local SM89 probe calls the existing MMQ kernels directly using finite packed synthetic weights, Q8 activations, FP32 output and the existing Stream-K partition/fixup rule. It compares IQ3_S and IQ3_XXS at 17408×5120 and 5120×17408, with 256/512/1024/2048/4096 columns. Each case warms both arms and takes 12 alternating CUDA-event samples per arm. The CPU build was active and WDDM desktop activity was present. Results are screening measurements. The relevant independent codec oracle, BF16 epilogues, graph, tails, model and task-level gates remain open.

| Candidate versus its control | J64 duration change, min / median / max | Bit-exact cases | Disposition |
| --- | ---: | ---: | --- |
| J64 versus existing J128 | +20.09% / +29.65% / +69.23% | 10/20 | Reject the generic change for the measured prefill routes. |
| J64 with minimum two blocks per SM versus uncapped J64 | −34.32% / +5.26% / +58.92% | 20/20 | Reject a general register cap. |
| J64 with minimum two blocks per SM versus existing J128 | −17.88% / +35.14% / +68.25% | 10/20 | Reject a global change. Keep one shape under evaluation. |

Uncapped J64 reduced registers per thread from 254 to 168 and dynamic shared memory from 57,856 to 48,384 bytes. Neither variant had compiler spills. J64 differed from J128 by up to 0.000152588 absolute and 3.87643e-7 relative L2, consistent with the differing Stream-K partition. The two-block launch bound reduced J64 to 128 registers. `ptxas` reported 20/28 spill-store/load bytes for IQ3_S and 32/40 for IQ3_XXS. All capped-vs-uncapped J64 outputs matched exactly.

IQ3_XXS 17408×5120 at 1024 columns was the sole winner in the first direct capped-J64/J128 screen. Its median CUDA-event duration changed by −17.88%, −26.81% and −7.91% over three runs. All 17,825,792 values matched in each repetition. Both executables' short-event sample ranges overlapped and the best J128 samples were faster than the best capped-J64 samples. The artifact has 15 gate/up bindings of this format and shape. A fresh screen without active compilation and then a production route check are needed to determine whether the candidate matters under the P4096 profile. Raw outputs include the non-winning cases and per-arm ranges.

The standalone FP32 IQ3_XXS replay also ran with varying stored D4 Q8 activation scales. A separate CPU translation unit decoded the packed IQ3_XXS bytes using the GGUF codebooks, decoded the transposed Q8 blocks and accumulated a scalar FP64 dot. The predetermined check was absolute error divided by `max(1, abs(reference))` at most 2e-5. Both MMQ routes passed across 640 sampled coordinates per arm at the two projection shapes and five widths, including tile edges. Worst scaled error was 1.71e-5 across the ten cases and 5.40e-6 at the candidate shape. The two GPU routes matched all output bits at that shape. Its one alternate-scale timing sample was **3.77% slower** than J128 during the active build. This adds a contradictory timing sample. BF16, tails and model-level benefit are still open. See `iq3-oracle-screen.log` and `iq3-regcap/iq3-oracle.cpp`.

Run files are `iq3-tile-screen-first.log`, `iq3-regcap-screen-first.log`, `iq3-vs-j128-screen*.log`, their summary JSON files and the isolated build commands and compiler logs. Source provenance is the PR #75 probe by SLP-DEV1, adapted locally to compare widths and a launch bound. The first register-bound build duplicated the vendor header by using a different filename. The subsequent canonical-path overlay fixed the duplicate dependency, and compilation and live screening succeeded. Production kernels were outside these isolated executables.

## Greedy target licensing

The RC2 CLI ran the pinned `bench/fixtures/greedy_target/cuda.messages.json` fixture in K0 and DFlash2 K7/N0 with seed 42, greedy, RK8V4, FP16 GDN and P4096. Both arms had a 196608 logical context and 196608 physical KV capacity. An initial CLI start with physical capacity 227008 failed. The cache-disabled CLI configuration bounds physical KV by its logical window, unlike the serving hybrid cache. These instrumented runs verify behavior, and their timings are excluded from performance measurements.

The strict analyzer independently recomputed the argmax of each of the 71 valid target columns over 11 DFlash2 rounds and checked accepted prefixes and bonus counts. All 47 licensed tokens matched the full published sequence after the prefill token in order, of which 36 were accepted drafts. Both arms produced the same 48 output IDs. At the first comparable decode position, 68, logits differed by up to 1.816, and both routes still selected token 1144. The trace establishes licensing for this fixture. It does not locate the first changing layer or cover the historical prompts where greedy output differs. Raw tensors and `audit-required-license.json` are under `rc2-license-audit-fit/`. The trace analyzer suite passed 15/15.

The freshly linked `ninfer_tests.exe ninfer_qwen3_5_loading_real_test --artifact <Huihui> --speculative dflash2 --vision` passed. It validated GPU loading and native inputs, reporting 1,229 loaded parents, 14,277,813,248 device bytes and vocabulary 248,077. Build and loader logs are `build-native-qualification.log` and `native-test-run/loading.log`.

## Benchmark client verification

`py -3.11 -m py_compile bench/agentic_ab/runner.py tests/test_agentic_ab_stream.py` succeeded. The stream, serving load and serving corpus suites passed 37/37 at `8d81ffc41`. Live OpenAI Chat smoke used the RC2 server with 8 GiB on port 18189 and passed again on that revision. The short response passed with `finish_reason=stop` and usage, the scheduled disconnect hit the requested abort path, and the retry with the 14,402-token prompt completed with the expected answer and valid usage. The 1.1 s observed disconnect after a 100 ms timer includes server/client transport delay on this run. Continued tool-call assembly is covered by stream fixtures. GPU kernel timing and model speed were outside the benchmark-client change.

The standalone HTTP contract smoke initially timed out because it required the entire health JSON to equal `{"status":"ok"}`. RC2 includes a version field. Commit `6b4c70782` checks the status field and adds a regression test. The live retry passed Chat Completions, Responses including stored-state continuation, basic Vision, and Anthropic checks. A separate forced-tool stream on each of the three APIs reconstructed the exact Unicode argument `Grüße` and verified its protocol termination. The local tool checker initially treated a null optional usage value as an object, then passed after checking the final usage frame. Logs are under `serve-contract-rc2-8g/`. A newer four-request real edit replay filled all four SSE-gap fields. The build was running during these correctness checks.

The six successful Qwen Code 0.29.1 requests in the RC2 8 GiB reference run logged `requested_reasoning_effort=null`, `enable_thinking=true` and an effective budget of 16384. The configured xhigh is a server default. The logged field is reserved for explicit client choices by `src/serve/translate.cpp`.

Local run directory `profiles/bench/rtx4090-qwen-roadmap-20261202/` contains the launcher JSON, hashes, GPU snapshots, startup logs, both scored replay traces and `stream-smoke.py`. Use `host-cache-diagnostic.json` for full diagnostic values. Historical RC2, including its single-sample 32K and 128K wall regressions, is documented in [RC2 release validation](rtx4090-v019-rc2-release-validation-2026-12-02.md).


## Handoff continuation: native diagnostic failures and matched adaptive driver

The existing worktree was clean at `576c092c2` (15 local commits). The native
qualification status journal completed the loading test but recorded five
failures (greedy replay and four shared-width cases). Review of the saved
greedy token lists, independent of the failing logprob reducer, reproduces:

| Fixture | Compared arms | First differing output ID (1-based) |
| --- | --- | ---: |
| MMQ | K0/K5 | 130 |
| MMQ | K0/K7 | 208 |
| MMQ | K5/K7 | 130 |
| Scheduler | K0/K5 | 37 |

All five saved traces contain 256 generated IDs; their logprobs-disabled and
logprobs-enabled ID sequences match within each arm. The Scheduler K5 trace
contains only 252 content logprob rows and includes generated special markup.
The strict reducer correctly rejected that file; Scheduler K7 was not run.
The shared-width test reported an invalid vector subscript on its first
C2 case in all four RK4V4/RK8V4 graph/eager arms. A plausible cause is the
first generated token being filtered from the content logprobs of the
synthetic prompt. Both test-only paths now request raw presentation for
token-level diagnostics (the original historical shared-prompt fixture
keeps its existing presentation), and the shared-prefill reader checks for
one aligned token/logprob before indexing. The reducer still rejects
incomplete or misaligned traces. No production arithmetic or tolerance has
changed. Fresh native compilation and GPU reruns are required to confirm
the proposed fixes; the failed original logs remain evidence. Layer
localization and independent numerical oracle remain open.

### Full 24 GiB host cache feasibility and adaptive comparison

The original auto-capacity controller started the full production host
cache successfully on the first fixed and adaptive arms. This supersedes
the earlier startup blocker for those two starts, not for all desktop
memory-pressure conditions. First scored pair, same RC2 binary and
196608 logical context:

| Metric | Fixed K7 | Adaptive |
| --- | ---: | ---: |
| Correct tasks | 3/3 | 3/3 |
| Completed requests | 16/16 | 15/15 |
| Physical KV tokens | 227008 | 207744 |
| Task wall seconds | 76.943 | 107.140 |
| Computed prefill tokens | 173540 | 258541 |
| Reused prompt tokens | 269119 | 351859 |
| Completion tokens | 3237 | 2286 |
| Drafted / accepted | 4975 / 2553 | 3621 / 1789 |
| Client TTFT P50 seconds | 0.106 | 0.135 |
| Peak board VRAM MiB | 23512 | 22917 |
| Median board power W | 490.395 | 491.720 |
| Peak sampled GPU temperature C | 78.21 | 79.93 |

The physical KV pools differ by 19,264 tokens. The adaptive arm has a
different tool/reasoning trajectory and computes 85,001 more prefill
tokens. This pair is correctly labeled configuration_mismatch, not a
qualified estimate of controller speed. GPU samples (348 fixed, 461
adaptive) cover startup and the replay and are board-wide. The preexisting
controller is not modified while its auto-budget diagnostic runs.

A reusable native Windows driver, `bench/agentic_ab/adaptive_replay.py`,
pins the same explicit physical KV capacity in both arms (initial
recommendation 196608), verifies policy, actual capacity and host-cache
budget from the startup journal before running tasks, rejects confounded
or failed pairs, alternates order and captures task, transport, queue
and board-wide GPU telemetry. It was dry-validated against the actual
launcher JSON: the arms differ only by `--adaptive-mtp` when comparing
the common argument template. Added eight Python tests for capacity,
policy, scoring and board telemetry; plus two strict raw-logprob tests.
All 39 selected Python tests passed. Native execution of the new driver
and C++ changes is pending a free verification window. Do not start a
second inference/compilation alongside the existing controller. No
default or production launcher changes; R03.1/R03.3/R09.3 remain open.


## Second handoff: native rerun and complete auto-budget screen

Native SM89 rebuild of `bd79a35d8` completed all 8 build steps. The
new qualification run in `native-test-handoff/` passed explicit Huihui
loading (20.406 s) and all six K0/K5/K7 raw-logprob traces (96.609 s).
The strict reducer now completes both fixtures with exactly 256 generated
tokens and aligned logprob rows per traced arm; recording logprobs leaves
each arm's token sequence unchanged. First differing generated ID:

| Fixture | K0 vs K5 | K0 vs K7 | K5 vs K7 |
| --- | ---: | ---: | ---: |
| MMQ | 130 | 208 | 130 |
| Scheduler | 37 | 37 | 45 |

This reproduces the route-dependent differences and corrects the
presentation/trace mismatch, not the underlying arithmetic. The exact
first divergent layer and higher-precision reference remain open.

All four original shared-width reruns progressed beyond the previous
vector-index failure but encountered the requested 9-token suffix
being shorter than the template's rendered minimum. The new width fixture
continues a final assistant prefix and marks the complete user boundary;
historical shared-prefill chat fixtures are unchanged. The native test
rebuilt successfully. In the first RK8V4 graph-default run, every
requested width was actually executed and the shared frontier was 384.
No tolerance was altered.

| Widths | Largest absolute logprob/readout delta | Outcome (0.26 tolerance) |
| --- | ---: | --- |
| 22 + 42 | 0.246109 | PASS |
| 23 + 42 | 0 | PASS |
| 22 + 43 | 0 | PASS |
| 9 + 64 | 0 | PASS |
| 9 + 65 | 0.284739 | FAIL |
| 9 + 24 + 25 + 27 | 0 | PASS |
| 24 + 25 + 27 + 43 | 0 | PASS |
| 64 + 64 + 64 + 64 | 0.316075 | FAIL |

The 9+65 case is outside the present experiment's per-segment <=64 guard;
64x4 lies inside the guard and must be investigated independently. All
observed selected token IDs matched in these width cases. The native
test as a whole is a failure, not a pass. Raw evidence:
`shared-width-fixture-rk8v4.log`. R03.3 remains open, including RK4V4,
eager and other coverage. Do not enable the arithmetic experiment by default
or widen the tolerance to make this pass.

### Five auto-budget fixed/adaptive pairs

All ten RC2 launches with the 24 GiB host cache completed: 30/30 scored
tasks and 155/155 joined client/server requests. All five pairs differ
in effective KV capacity (fixed 227008, adaptive 207744), so the strict
controller reports zero qualified isolated pairs.

| Pair | Fixed task wall s | Adaptive task wall s |
| ---: | ---: | ---: |
| 0 | 76.943 | 107.140 |
| 1 | 83.36 | 109.90 |
| 2 | 80.583 | 95.412 |
| 3 | 72.013 | 100.71 |
| 4 | 75.455 | 98.839 |
| Median | 76.943 | 100.706 |

Adaptive median is about 30.9% slower in this auto-budget screen. Both
arms repeat their task/token trajectories across seeds; this is one
workload, not five independent task families. For pair zero the adaptive
arm used 473 K7 and 12 K3 neural rounds, no selected-width transitions,
and 12 n-gram rounds. Its larger prefill workload and different reasoning/
tool trajectory, different physical budget, and startup calibration
prevent attributing the wall delta directly to the controller. Keep fixed
K7 and production settings. The matched-capacity three-pair run was
started with 196608 explicit KV tokens in both arms, full 24576 MiB host
cache, same RC2 launcher and reference; its results are not yet qualified.
Evidence is retained separately under `adaptive-matched-24g/`.


The initial explicit-capacity launch was rejected by the CLI because the
CheckOnly launcher included `--kv-headroom-mib 1024`, which is valid only
with automatic capacity. The isolated argument builder now removes that
flag/value pair from both arms without editing the original launcher.
A regression test covers the actual flag combination, preservation of
the source arguments and a missing value. The selected Python suite is
40/40 passing. The original failed startup is retained; the corrected
three-pair run uses `adaptive-matched-24g-v2/` instead. No throughput
result is claimed for the failed start.


## Third handoff: matched-capacity result and shared-prefill localization

The corrected RC2 replay completed all three fixed/adaptive pairs at
196608 explicit KV tokens, 24576 MiB host cache, RK8V4, FP16 GDN, P4096,
C1, DFlash2 K7 and ngram 24/min-match 12. All 18 scored tasks and all
93 joined client/server requests passed.

| Pair | Fixed task wall s | Adaptive task wall s | Adaptive change |
| ---: | ---: | ---: | ---: |
| 0 | 86.846 | 107.869 | +24.207% |
| 1 | 76.592 | 102.857 | +34.292% |
| 2 | 79.898 | 100.375 | +25.628% |

Median paired change +25.628%. Absolute per-arm medians 79.898 s and
102.857 s. Unlike the prior auto-budget screen, all three pairs meet
the driver's explicit effective-configuration and scoring gates.
The adaptive trajectory still computes about 258400 prefill tokens
versus 173540 for fixed; output/agent trajectories differ. This is
end-to-end scored workload evidence, not an isolated kernel throughput
measurement or a full 15-minute Qwen Code replay. Reject enabling
the present adaptive controller as the default on this profile.
R09.3 has matched screening evidence, but broader controller ports
and acceptance gates remain open.

### Shared-prefill boundary localization

A test-only selector `NINFER_HYBRID_SHARED_PREFILL_CASE` selects a
comma-separated width case without changing the default eight-case
suite. Unknown selectors fail instead of silently passing. The
opt-in `NINFER_SHARED_PREFILL_TRACE` diagnostic records per-column
64-bit FNV-1a fingerprints of residuals at the layer input, after
the mixer and after the FFN, and layer-zero GDN intermediates. It
requires eager execution and is restricted to small single-device
prefills. Synchronous copies invalidate timing measurements.
The analyzer requires one packed pass, complete stage coverage and
unique standalone-to-packed alignment by input fingerprints; it
rejects ambiguities and missing rows. Fingerprint equality is not an
independent numerical accuracy oracle.

Actual Huihui RK8V4, FP16 GDN, four 64-token suffixes, scoped
arithmetic enabled, eager:

| Observation | Result |
| --- | --- |
| Input residuals | All four lanes match |
| First differing layer | Layer 0 mixer, all lanes |
| Normalized hidden, g and beta | All columns match |
| Post-convolution query | 7, 5, 12, 16 differing columns |
| Output gate | Differences in all lanes |
| Largest final readout delta | 0.316075 (FAIL at 0.26) |

A second separately compiled diagnostic reference
(`NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_GDN_PROJECTION=1`, only
inside the existing experimental arithmetic guard) splits the GDN
input projection into its original per-segment widths. This leaves
the shared cache and recurrence transactions unchanged. With that
reference, every observed intermediate through the gated norm
matches for all four lanes. The first remaining difference is now
the GDN residual/output projection, affecting 35, 36, 35, 31 columns.
The largest final readout delta falls to 0.262554, still above
the unchanged tolerance. Neither candidate is qualified for default
use. This localizes an additional width-dependent arithmetic
difference, rather than proving the packed projection inaccurate
relative to high precision. Further route-level isolation, a
higher-precision oracle, and performance tests are necessary.

Trace data and summaries are in `trace-64x4-rk8v4/`,
`trace-gdn-64x4-rk8v4/` and `trace-gdn-split-64x4-rk8v4/`.
The three native rebuilds succeeded. Six new analyzer tests and
the prior selected regression suite passed (46/46 total).
No production launcher or installed runtime changes. The diagnostics
are opt-in; the experimental arithmetic flag stays off by default.


## Fourth handoff: projection reference, Q8 screen and FP16 ReplaySSM baseline

The new opt-in GDN output projection reference
(`NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_GDN_OUTPUT=1`, inside the existing
arithmetic guard and without a carried packed vector activation) was
built and tested with the input projection reference enabled. RK8V4,
FP16 GDN, eager, four 64-token suffixes: all eleven observed layer-zero
GDN stages match the standalone fingerprints across all four lanes.
The first residual mismatch is now layer-zero FFN output (32/37/37/32
columns). The largest final logprob/readout delta is 0.296021,
so this is another failed numerical qualification, not an improvement
to the final readout tolerance or a performance candidate. The earlier
input-only reference measured 0.262554. Logs:
`trace-gdn-in-out-64x4-rk8v4/`, `trace-gdn-in-out-64x4-rk8v4.log`.
Keep the default off; R03.3 remains open.

### R05/R07: actual SM89 Q8 GateUp and IQ3 follow-up

The no-concurrent-build IQ3_XXS 17408x5120, 1024-column capped-J64/J128
comparison gives 0.828448/0.758272 ms, +8.47% duration, with all
17,825,792 values bit-exact. The earlier apparently winning shape
does not qualify: the latest isolated timing contradicts the initial
wins, as did the independent-oracle alternate-scale screen. Do not
route this shape to J64 by default.

The RC2 measured-range 8K Nsight kernel list contains the legacy Q8
K-split DFlash2 SwiGLU route: 34816x5120, 8-column capacity, four K
warps, two-block launch bound, shared scales, direct fused SwiGLU
epilogue. This is the actual measured route, not a generic W8 GEMM.
The old UDP commit d011700d6 changes scale access, unroll and launch
bounds for a different code generation state. Shared scales are
already present here. The standalone SM89 screen reuses that exact
GateUp contraction and epilogue, with a generated header overlay that
changes only the K-group unroll declaration. No product header or
route is modified. Native CUDA 13.4.92, 3/5/7/8 live columns, 15
alternating samples of ten calls per variant, three fresh processes.
All 60 rows report finite, bit-exact BF16 output versus their base
(12 controls and 48 candidate rows). This is same-implementation
parity, not an independent high-precision oracle.

| Variant | Registers | Local bytes | Min / median / max duration change vs matched base |
| --- | ---: | ---: | --- |
| Base | 80 | 0 | reference |
| Unroll 4 | 80 | 0 | -17.008 / -0.260 / +18.313% |
| Unroll 4, min 4 blocks | 80 | 0 | -14.060 / +0.083 / +21.878% |
| Base unroll, min 4 blocks | 80 | 0 | -16.583 / +0.102 / +18.740% |
| Unroll 1 | 74 | 0 | -16.359 / -0.036 / +19.503% |

All variants use 8448 bytes static shared memory. The launch bound
is a compiler constraint, not measured resident CTAs. The current
base has no compiler spills and none of these candidates establishes
a reproducible speed improvement. Reject this scoped direct port for
integration, not all Q8 shape/route research. The W8 upstream result
cannot be transferred to the current implementation by assuming its
reported register count.

Reproduction from a VS x64 native command prompt:
```cmd
py -3.11 tools\bench\prepare_q8_ksplit_unroll_screen.py --out <new-directory>
nvcc -arch=sm_89 -std=c++20 -O3 -DNINFER_SM8X_COMPAT=1 -DNINFER_TIER_AMPERE=1 -DNOMINMAX -DWIN32_LEAN_AND_MEAN --extended-lambda -Xcompiler=/MD,/Zc:preprocessor,/Zc:__cplusplus,/utf-8 -Xptxas=-v -I src -I include -I <new-directory> tools\bench\q8_ksplit_unroll_screen.cu -o <new-directory>\q8-unroll-screen.exe
```
The overlay generator refuses to overwrite an existing file or
silently adapt a changed declaration, and prints the source hash.
Local compiler and run logs are in `q8-unroll-screen/`.

### R10: FP16 recurrent state benchmark

The existing ReplaySSM microbenchmark hardcoded FP32 states both in
the all-layer fold and in the recurrent record path. It now supports
`--state fp16|fp32` (default unchanged: fp32), allocating the actual
dtype, using the dtype in the Tensor and state-pool spec, and reporting
state traffic with the actual element size. An explicit
`ninfer_gdn_replay_probe` target reuses its bundled benchmark object
and does not build every unrelated benchmark. It is excluded from
the default build. Native compilation/linking succeeded.

```cmd
cmake --build build/roadmap-sm89 --target ninfer_gdn_replay_probe
build\roadmap-sm89\bench\ninfer_gdn_replay_probe.exe --profile 27b --state fp16 --width 8 --batch 1 --commits all --valid dense --warmup 5 --repeat 25
```

Two counterordered runs at the actual K7 verification width 8,
48 layers / 48 value heads, C1, five warmups and 25 samples:
`fp16, fp32, fp32, fp16`.

| Component | State | Warm median us (two runs) | Cold median us (two runs) |
| --- | --- | --- | --- |
| Fold, commit 1 | FP16 | 129.73 / 128.00 | 116.77 / 115.71 |
| Fold, commit 1 | FP32 | 311.30 / 318.46 | 263.30 / 267.30 |
| Fold, commit 8 | FP16 | 175.10 / 168.96 | 179.30 / 173.06 |
| Fold, commit 8 | FP32 | 320.51 / 326.46 | 284.67 / 605.18 |
| Record, one layer | FP16 | 11.26 / 10.37 | 13.31 / 12.29 |
| Record, one layer | FP32 | 11.23 / 12.26 | 13.31 / 14.34 |

The fold's state/record storage is zero-initialized by the existing
synthetic benchmark and is not a representative accuracy fixture or
a direct model throughput measurement. The mixed B1 row commits
zero and is a launch/control measurement, not a transition measurement.
Cold FP32 commit-eight varies substantially. These baselines confirm
why testing the actual FP16 state is important; they are not a new
speedup over the already FP16 production setting. Neroued's closed-form
record/fold and BF16 state ports remain open, with numerical and
real-artifact gates required before acceptance.

### R11.5: matched host-cache sweep prepared, live run blocked

The counterbalanced `host_cache_replay.py` driver compares fixed K7,
8/12/24 GiB host cache at identical explicit KV capacity. All three
budgets must pass effective startup checks, scoring and native request
joins; the reducer reports per-round deltas against 24 GiB only for a
complete valid round. Selected Python regression suite 49/49.
At preparation the host had 18,288,632 KiB free physical RAM
(about 17.44 GiB), with vmware-vmx working set about 22,168 MiB.
The 24 GiB pinned allocation cannot fit in that window. No VM or
unrelated process was stopped, no 24 GiB sweep was started, and no
host-cache recommendation is inferred from this unexecuted test.
Production launcher and installed runtime unchanged.


## Fifth handoff: matched host cache and closed-form SM89 fold candidate

### R11.5 completed bounded replay

The VM was gracefully shut down at the operator's request; the
physical RAM availability increased to about 35.7 GiB. Three rotated
rounds of 8/12/24 GiB host budget, at identical physical 196608 KV
capacity, fixed K7, RK8V4, FP16 state, C1, P4096 and the pinned RC2
launcher, all qualified: 27/27 scored tasks and 144/144 native joins.

| Budget | Per-round wall seconds | Median seconds | Median paired duration change vs 24 GiB |
| --- | --- | ---: | ---: |
| 8 GiB | 68.859 / 69.430 / 69.436 | 69.430 | -0.08595% |
| 12 GiB | 69.285 / 69.389 / 69.460 | 69.389 | -0.07538% |
| 24 GiB | 69.352 / 69.441 / 69.495 | 69.441 | reference |

All nine runs have identical 173540 computed prefill, 269119 cache-hit
tokens, 3237 completion tokens, 4975 drafted / 2553 accepted tokens,
683 decode rounds and 240799744 restored host bytes. Startup journals
confirm budget values; host KV capacity and host state slots at startup
are zero in each arm. These are budget comparisons for the existing
hybrid cache, not a fully occupied pinned cache or a capacity pressure
test. No additional hit benefit was observed and the timing differences
are negligible. Retain the launcher as-is pending a long-context
eviction/edit/branch workload. Evidence: `host-cache-matched/`.

### R10.2: recurrence-only closed-form ReplaySSM SM89 prototype

Source: Neroued/ninfer commit 65148de2a033b510028717fb944f5ec2172b2736
(2026-11-25), specifically the pre-solved delta, decay and closed-form
linear fold idea. The upstream implementation targets a different
record ABI and RTX5090/DGX Spark; a direct cherry-pick is inappropriate.
The local `tools/bench/gdn_linear_fold_sm89.cu` is a standalone native
CUDA prototype, with independent storage, using the existing FP16
load/store, BF16 raw key normalization and FP32 transition primitives.
No public ABI, model dispatch, convolution history or graph state is
modified. The raw reference uses the same per-warp 4-row recurrence
as the existing SM89 raw-record fold. It excludes convolution work
on both sides.

The record kernel emits FP32 delta and alpha for each valid position,
without updating persistent state. The candidate uses a shared suffix
decay product and scaled normalized key, then streams FP16 state
through FP32 outer-product accumulation and rounds only at writeback.
Positive decay products that underflow the normal FP32 range trigger
sequential application; represented zero resets the state. Full
integration would emit delta/alpha during verification, rather than
run the standalone record kernel separately. The candidate does not
test the incremental overhead of recording while computing logits.

Geometry 48 layers, 48 value heads, 16 key heads, 128x128 state,
physical verification width 8. Four input modes: ordinary random
finite data, -50 log-decays causing suffix underflow, -120 log-decay
representing zero, mixed valid lengths including zero. All prefix
commits 0..8, nonzero deterministic starting states, BF16 input and
FP16 final state. Four candidate geometries (4/8 warps per full head,
4 warps per 32 rows, 8 per 64 rows) and in-place writeback with the
8-warp full-head geometry are compared to raw reference.

Native build 2 passed. All 36 input/commit cases, 180 full-state
comparisons (37,748,736 elements each), zero tolerance violations.
Independent double-precision sequential oracle covers five selected
heads per case including zero-commit preservation; 152 nonzero
comparisons and 28 zero-commit checks. Maximum sampled absolute
error to the FP16-rounded oracle is 1.52587891e-5 for both reference
and candidate; maximum sampled candidate/reference difference is
7.62939453e-6. Fixed absolute threshold 0.000125; this is mathematical
consistency, not bit-exact equality or a long-session model quality
claim. Underflow mode uses sequential fallback for all 2304 heads
at commits 4..8; normal mode never falls back. No compiler spills.

Run 2 median CUDA-event time, microseconds, 5 warmups and 25 samples:

| Commit | Raw | 4 warp | 8 warp | 32-row tile | 64-row tile |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 160.768 | 166.816 | 161.792 | 161.792 | 161.792 |
| 4 | 163.840 | 168.832 | 164.864 | 164.832 | 162.464 |
| 8 | 164.864 | 173.056 | 167.936 | 168.992 | 166.720 |

Run 1 also shows no material advantage for the original full-head
candidate. Raw FP16 state read/write alone is 150,994,944 bytes
per full C1 fold, so around 915 GB/s at 165 us before record traffic.
A closed-form candidate cannot eliminate the state IO floor. The
new FP32 delta planes also increase record traffic compared with raw
BF16 values. This isolated prototype has no reproducible >=5%
advantage even before verification/ABI costs, and is not qualified
for model integration. Retain the current raw record/fold route.
R10 remains open for other ideas such as state placement, FP16
memory scheduling and distinct graph/verification profiling.

Reproduce from a VS x64 native command prompt:
```cmd
nvcc -arch=sm_89 -std=c++20 -O3 -DNINFER_SM8X_COMPAT=1 -DNINFER_TIER_AMPERE=1 -DNOMINMAX -DWIN32_LEAN_AND_MEAN --extended-lambda -Xcompiler=/MD,/Zc:preprocessor,/Zc:__cplusplus,/utf-8 -Xptxas=-v -I src -I include tools\bench\gdn_linear_fold_sm89.cu -o gdn-linear-fold.exe
gdn-linear-fold.exe
```
Evidence: `build-linear-fold-sm89-v2.log`, `linear-fold-sm89/run2.log`.
Production profile and runtime unchanged.


## Sixth handoff: DirectStorage qualification, transfer calibration and graph reservation

### R12: DirectStorage SDK works, current writable store cannot use it

Downloaded the project's pinned Microsoft.Direct3D.DirectStorage 1.3.0
SDK into ignored local evidence, built the real reader/store/bridge
with MSVC on Windows 10 Pro build 19045.7846, and ran
`tools/bench/disk_kv_directstorage_probe.cpp` on a fresh synthetic cache.
No production cache was opened or modified. The standalone reader
contract passes: invalid later empty range leaves the earlier
destination intact; valid read after rejection, out-of-file read
failure, recovery, empty batch. Actual disk-tier probe deliberately
fails when a read silently falls back.

Two safety issues corrected in the optional reader:
- Validate all ranges before enqueueing any request (including zero
  length, null destination, uint32 size limit and offset overflow).
  EnqueueRequest can implicitly submit before the final explicit Submit.
- After cancellation fails to settle a timed-out batch, close/reset
  the queue before returning false and permitting reuse of borrowed
  destinations. Microsoft documents that no requests can complete
  after Close returns. Close can itself block on the driver; this
  does not promise a hard timeout. The stuck-driver path was not
  artificially induced on this system.

References:
https://learn.microsoft.com/en-us/windows/win32/dstorage/dstorage/nf-dstorage-idstoragequeue-enqueuerequest
https://learn.microsoft.com/en-us/windows/win32/dstorage/dstorage/nf-dstorage-idstoragequeue-close

Separate successful DirectStorage restore and fallback batch counters
were added to DiskKVBridgeStats; they are internal statistics, not
yet exported in the serve journal. The 1,671,168-byte synthetic page
stride matches the observed RK8V4 host page-group geometry. Two runs
of the probe: standalone reader contract PASS, 0 direct / 6 fallback
batches each at the initial eight-page point; normal CRC-checked
positioned reads succeeded. The second probe calls the native
IDStorageFactory directly against the same file with store closed
and writable: 0x00000000 vs 0x80070020 (sharing violation).
Normal reads about 7.3--7.5 GB/s on this warm synthetic fixture;
no DirectStorage bandwidth number, since all bridge reads fell back.
The file layout and persistent writable mapping are unchanged.
Current SDK lacks an alternate share-write OpenFile overload.
A read-only immutable cache generation/segment design, compatible
with concurrent spill and CRC verification, is needed before
enabling DirectStorage on this path. Do not remove locking or change
file permissions to bypass this. No full DirectStorage-enabled model
build or cold disk-to-GPU restore qualification yet. Evidence:
`directstorage-probe-run1.log`, `directstorage-probe-run2.log`.
Normal standalone native MSVC disk store and bridge regression tests
both passed (SDK flag off).

Reproduce the isolated probe with the official SDK package's
native/include, native/lib/x64/dstorage.lib and two x64 runtime DLLs
next to the probe executable. Use a fresh output directory:
```cmd
cl /std:c++20 /EHsc /O2 /MD /DNOMINMAX /DWIN32_LEAN_AND_MEAN /DNINFER_DIRECTSTORAGE=1 /I src /I <sdk>/native/include /Fe:disk-kv-probe.exe tools/bench/disk_kv_directstorage_probe.cpp src/core/direct_storage_reader.cpp src/core/disk_kv_bridge.cpp src/core/disk_kv_store.cpp /link <sdk>/native/lib/x64/dstorage.lib delayimp.lib /DELAYLOAD:dstorage.dll
disk-kv-probe.exe <fresh-directory>
```

### R13: production KV transfer primitive calibration

Built and executed `ninfer_context_transfer_bench --suite transfer`
without loading model weights. Existing synthetic page-major and
head-major fixtures, actual production copy primitives. First run
2 warmups / 9 samples, repeat 5 warmups / 21 samples. Both reject
the full fit (threshold 35% p95 error; no preset written).

| Direction | Initial train / validation p95 | Repeat train / validation p95 | Gate |
| --- | ---: | ---: | --- |
| D2H | 23.31 / 21.86% | 27.16 / 24.97% | PASS twice |
| H2D | 27.43 / 26.34% | 26.81 / 27.90% | PASS twice |
| D2D | 43.53 / 24.87% | 44.57 / 38.61% | FAIL twice |

This is a cost model fit problem, not a demonstrated transfer
correctness error. Do not weaken the acceptance threshold. Need
isolate contiguous vs many-copy D2D latency and quantify WDDM
submission overhead before altering the model. Evidence:
`kv-transfer-sm89.json`, `kv-transfer-sm89-repeat.json`.

### R14: graph allowance startup screen on the real RC2 profile

Added `bench/agentic_ab/graph_budget_startup.py` and two regression
tests. The initial six starts failed before loading weights because
the journal was relative to the installed executable directory;
fixed by resolving the output path. Six fresh starts in v2 all
reach ready. Fixed K7/N24, P4096, C1, RK8V4, FP16, 196608 logical
tokens, 8192 MiB host budget, installed RC2. Automatic arms keep
the original 1024 MiB KV headroom; explicit arms pin physical KV
capacity at 196608 and remove auto headroom.

| Arm | Planned graph MiB | Net observed MiB | Physical KV tokens | Startup free MiB |
| --- | ---: | ---: | ---: | ---: |
| Explicit default | 960 | unknown | 196608 | 2371.71 |
| Explicit 256 | 256 | 29.03 | 196608 | 2376.71 |
| Explicit 128 | 128 | 7.21 | 196608 | 2376.71 |
| Auto default | 960 | 128 | 227008 | 1629.19 |
| Auto 256 | 256 | 128 | 255296 | 925.19 |
| Auto 128 | 128 | 128 | 260416 | 797.19 |

The explicit default has a nonpositive net free-byte decrease;
correctly marked unknown, not zero graph allocation. All five
other observations are within their allowance, but the counters
are device-wide WDDM observations, not allocator accounting.
The automatic 256 MiB candidate gains 28288 physical KV tokens
(+12.46%), or about 704.44 MiB of KV payload, at the same logical
context. This spends reserve on cache, not higher model context
or faster token generation. Automatic 128 MiB consumes all its
observed allowance and leaves less than 800 MiB startup free;
do not pursue it as the first candidate. The 256 MiB candidate
still leaves less than nominal 1024 MiB free after startup.
Require repeat startup, near-limit prefill/decode, edit/branch
cache pressure and scored agentic replay with correct results,
OOM/driver stability and headroom before changing the launcher.
No startup-only performance conclusion or default change.
Evidence: `graph-budget-startup-v2/results.json`.

Selected Python regression suite 51/51. Native store/bridge tests
2/2. Full DS bridge qualification blocked by writable-file sharing.
Keep installed runtime and all production defaults unchanged.


## Seventh handoff: near-limit graph budget replay

Two counterbalanced pairs, installed RC2, same 196608 logical context,
RK8V4, FP16 GDN, fixed K7/N24, C1, P4096, 8 GiB host budget, automatic
physical KV capacity and 1024 MiB configured headroom. The real HTTP
completion endpoint consumes 195584 token IDs and emits 1024 tokens.
Branches A and B share 65536 tokens, then diverge; return to A after
B. Each fresh server subsequently runs three scored coding tasks.
The long prompt is a repeated fixed corpus, not independent code
repositories or a multi-hour soak.

All four arms completed: 12/12 near-limit requests, 12/12 coding
tasks, 72/72 joined coding API requests, no matching fatal diagnostics.
All six paired near-limit output token hashes agree. Physical KV
capacity 227008 vs 255296 in both pairs, +28288 tokens (+12.46%).
Coding trajectory and request counts match across the four arms:
4321 completion, 3077 thinking, 259504 computed prefill, 531558
cache-hit tokens, 6865 drafted / 3410 accepted, 910 decode rounds.

| Pair | Allowance MiB | A wall s | B wall s | A-return wall s | Coding wall s | Startup free MiB | Peak board used MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 960 | 78.078 | 59.672 | 2.344 | 102.932 | 1639.44 | 22874 |
| 0 | 256 | 78.906 | 59.781 | 2.328 | 102.955 | 841.09 | 23579 |
| 1 | 256 | 79.047 | 59.828 | 2.313 | 103.038 | 925.19 | 23578 |
| 1 | 960 | 79.000 | 59.859 | 2.359 | 103.021 | 1564.25 | 22876 |

Paired median coding duration +0.01949%, negligible. No long-request
duration regression exceeds 2%. A-return reuses 195583 tokens and
computes only one prefill token in all arms. Host restoration decreases
from 2725750784 to 1987094528 bytes, exactly 738656256 bytes (~704.44
MiB, -27.10%) in both pairs. This is a material transfer saving, not
a material end-to-end speed improvement. Candidate graph observation
128 MiB both arms; default 128 / 203.195 MiB. Maximum board temperature
82.18 C in control, 81.09 C candidate.

Original logger did not sample memory.free directly. On this host
used + free was observed around 24139 MiB (reported total 24564 MiB,
driver-reserved difference). Approximate free capacity at candidate
peak is therefore only ~560 MiB; this is an estimate, not a directly
sampled minimum. Do not select 256 MiB as production default from
these two text-only pairs: other WDDM clients, vision and long
sessions may require additional margin.

New driver `bench/agentic_ab/graph_budget_replay.py` now supports
256/384/512 MiB candidates, records actual board memory.free, and
separates functional qualification from release screen. Release
screen requires each pair to have matching three branch identities
and token hashes, both startup graph observations within allowances,
no >2% wall regression on any long request or aggregate coding tasks,
and at least 768 MiB directly sampled minimum board free (chosen
screening margin, not a universal safety guarantee). Two focused
tests added, selected suite 53/53. The 512 MiB candidate is next,
as a compromise between physical KV capacity and WDDM headroom.
No production launcher change.
Evidence: `graph-budget-long-replay/pairs.json`, per-arm journals,
scores, GPU samples and server logs. Original run used the earlier
driver with functional gates only; it is not retroactively called a
release-screen pass.


## Eighth handoff: 512 MiB candidate first pair and offline transfer fit

The extended graph-budget driver is running two counterbalanced pairs
against the 960 MiB control. Pair 0 passed every functional and release
screen gate. Physical KV capacity 227008 -> 244992 (+17984, +7.92%).
Actual minimum sampled board free VRAM 1264 -> 816 MiB (768 MiB floor).
Three near-limit output hashes match; 3/3 coding tasks and 18/18
coding requests in each arm. No fatal diagnostics. Cold A 78.281 ->
78.938 s (+0.84%), B 59.750 -> 59.843 s (+0.16%), A-return 2.344 ->
2.328 s (-0.68%), coding 102.99968 -> 103.03097 s (+0.03037%).
A-return restored host bytes 2725750784 -> 2256152576
(-469598208 bytes, -17.23%, ~448 MiB); still 195583 cache hit tokens.
Candidate measured graph net decrease 212.105 MiB, startup free
1181.19 MiB. Second candidate startup also yielded 244992 tokens,
128 MiB graph net decrease, 1097.34 MiB startup free.
Pair 1 is not yet complete; final reference arm is running.
No release/default change. Evidence `graph-budget-512-replay/`.

R13 offline investigation: both native transfer reports consistently
underpredict the 64 MiB/eight-operation contiguous D2D shape:
134.016 / 136.128 us measured versus 75.684 / 75.463 us predicted
(43.53 / 44.57% relative error). The existing cost function is
max(batch + operations * operation_ns, bytes * ns_per_byte).
Other errors depend on copy size and layout; e.g. 4 MiB/two and
four operations measured 13.312 and 12.288 us in the repeat.
This is compatible with distinct size-dependent copy and WDDM
submission behavior, but the cause is not established by these timings.

Added optional, offline NumPy tool `tools/bench/analyze_transfer_fit.py`.
Compares original coefficients with an additive nonnegative fit and
a partially overlapping roofline fit (max + alpha*min), alpha selected
only on original training points; evaluates both reports' held-out
points without using them to fit. This is floating-point exploratory
analysis with nearest-rank p95 and approximate ordering diagnostics,
not the production quantized fitter or acceptance implementation.

| Fit trained on | Model | Train p95 | Initial held-out p95 | Repeat held-out p95 |
| --- | --- | ---: | ---: | ---: |
| Initial | Original | 43.53% | 24.87% | 63.73% |
| Initial | Additive | 35.46% | 31.88% | 78.07% |
| Repeat | Original | 44.57% | 35.88% | 38.60% |
| Repeat | Additive | 39.81% | 34.70% | 56.66% |

Training-selected overlap was zero on both reports. Additive models
also introduced significant ordering inversions in the offline
held-out comparison (1 and 2). None passes the 35% training and
cross-report validation gate. Do not change runtime cost schema or
lower its tolerance. Next isolate CPU submission time versus CUDA
event time, contiguous operation-size bands and graph-replayed copies
under the same WDDM conditions. No GPU work launched in parallel
with the ongoing graph-budget qualification.
Evidence: `offline-transfer-fit-screen.json`.

Reproduce (optional NumPy):
```cmd
py -3.11 tools\bench\analyze_transfer_fit.py <initial.json> <repeat.json> --out <fresh.json>
```


## Ninth handoff: 512 MiB graph allowance passes text release screen

Both counterbalanced pairs completed. All 12 near-limit requests
and 12/12 scored tasks, 72/72 joined coding requests passed. All
six paired token hashes match; no fatal diagnostics. Both candidate
starts produced 244992 physical KV tokens vs 227008 in the control
(+17984, +7.92%), with identical logical limit 196608. Each A-return
restored 2256152576 bytes vs 2725750784 (-17.23%).

| Pair | Allowance MiB | A / B / A-return seconds | Coding seconds | Min sampled board free MiB |
| --- | ---: | --- | ---: | ---: |
| 0 | 960 | 78.281 / 59.750 / 2.344 | 102.99968 | 1264 |
| 0 | 512 | 78.938 / 59.843 / 2.328 | 103.03097 | 816 |
| 1 | 512 | 79.094 / 59.922 / 2.328 | 103.09653 | 816 |
| 1 | 960 | 79.016 / 59.859 / 2.328 | 103.05047 | 1266 |

Median paired coding change +0.03753%; every near-limit request
regression below 1%. Both 512 MiB graph observations (212.105 and
128 MiB) and both controls within allowance. All 2/2 release screen
pairs pass the selected 768 MiB directly sampled board reserve.
Peak candidate board temperature 81.32 C. This is a bounded,
text-only RC2 test on the 8 GiB host cache profile, not a general
release approval, and no evidence of faster decode. 512 MiB is the
preferred text candidate; the 48 MiB margin above the screen floor
is small. Vision and other WDDM clients remain important.

Added a separate vision screen using actual chat-completions API,
deterministic 512x512, 1920x1080 and 3840x2160 solid-color PNGs,
exact color scoring and server journal joins after filling the
near-limit cache. Re-check the 195584+1024 token sequence after
vision overlay use. Two counterbalanced 960/512 pairs, 8 GiB host
budget, same pinned RC2. Require matching text token hashes and
vision answers/usage, no fatal diagnostics, valid graph observations
and candidate board free >=768 MiB. This is a basic vision/overlay
safety test, not a broad multimodal accuracy benchmark. Started
as a native isolated job; results pending. No production changes.
Evidence: `graph-budget-512-replay/summary.json` and pairs.json;
vision evidence directory `graph-budget-512-vision/`.


## Tenth handoff: mixed vision screen passes correctness, fails headroom

Both vision pairs finished: all 12 image answers correct (RED/GREEN/BLUE),
matched output and usage, all eight near-limit requests completed with
identical 1024-token hashes. Every return reused 195583 tokens.
No fatal diagnostics; startup graph observations within allowances.
However, neither pair passed the 768 MiB board free floor.

| Pair | Graph MiB | Min board free MiB | Cold prefill+decode s | 4K vision s | Return s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 960 | 702 | 81.109 | 4.047 | 2.375 |
| 0 | 512 | 428 | 81.188 | 4.203 | 2.438 |
| 1 | 512 | 337 | 81.937 | 4.187 | 2.328 |
| 1 | 960 | 732 | 81.390 | 4.188 | 2.390 |

The 250 ms sample minimum is a board-wide observation, not an
allocator attribution. Correlating server request timestamps with
GPU samples yields per-request minima (MiB):
- 0-0: cold 740, 512px 893, FHD 908, 4K 930, return 702.
- 0-512: cold 428, 512px 537, FHD 535, 4K 523, return 512.
- 1-512: cold 337, 512px 549, FHD 586, 4K 477, return 465.
- 1-0: cold 775, 512px 873, FHD 871, 4K 817, return 732.
Thus the lowest candidate samples occur during cold text requests,
not the 4K encode; default minima occur on return. Do not attribute
all reserve pressure to vision. Desktop/WDDM conditions also vary
between the previous text and this mixed screen.

The real journal field is vision_overlay (not vision). Each image
executed one window, staged 295719424 bytes. Both control 4K requests
used an exclusive weight-tail window (603979776 evicted bytes);
both 512 MiB candidates used the free-KV tier (589299712 bytes,
zero exclusive windows). That is useful routing evidence, not a
concurrent decode speedup proof at C1. 4K prompt count 8189 including
text/control tokens in all four arms. Existing overlay algorithm
and image resolution remain unchanged.

Next mixed safety candidate: 512 MiB graph allowance, automatic
KV headroom 1664 MiB (+640 vs previous 1024), same 196608 logical
limit and 8 GiB host budget. Expect lower physical capacity than
the previous 512 candidate and potentially than the 960 baseline:
roughly 219k vs 227k, subject to actual startup. This trades cache
retention for margin, not an assumed speedup. Test against the
unchanged 960/1024 control using two counterbalanced pairs.
The new isolated driver supports a candidate-only headroom override,
requires actual vision_overlay windows, captures timings, and has
two regression tests for exact PNG encoding and non-mutating
launcher overrides. Selected suite 55/55. Job started; results
pending. No production profile change.
Evidence: graph-budget-512-vision/pairs.json, per-arm server.log,
journal.jsonl and gpu.csv; new graph-budget-512-vision-h1664/.


## Eleventh handoff: mixed headroom candidate passes, D2D submission diagnostic

The 512 MiB graph / 1664 MiB automatic KV headroom candidate passed
both mixed vision screens. All 12 image answers, all eight long
text requests, matching output hashes/usage and actual overlay
window checks passed. All returns reused 195583 tokens. No fatal
diagnostics and all graph observations within allowances.

| Pair | Graph / headroom MiB | Physical KV tokens | Min board free MiB | Cold s | 4K s | Return s |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 960 / 1024 | 227008 | 603 | 90.344 | 4.656 | 2.640 |
| 0 | 512 / 1664 | 219328 | 892 | 86.078 | 4.516 | 2.531 |
| 1 | 512 / 1664 | 219328 | 984 | 90.516 | 4.500 | 2.469 |
| 1 | 960 / 1024 | 227008 | 781 | 91.594 | 4.485 | 2.515 |

Candidate sacrifices 7680 physical tokens (-3.38%, 191.25 MiB
payload) vs control; worst sampled free VRAM improves by 289 MiB
(+47.93%). All four 4K requests used exclusive weight-tail windows.
The measured timing differences do not establish a general speedup;
different graph and headroom settings and background load contribute.
This is the preferred mixed safety candidate, not an unconditional
production recommendation. The text branch/coding screen used
512/1024, not 512/1664; therefore full production qualification
remains open. At this handoff only 18614580 KiB (~17.75 GiB) Windows
physical RAM was free, insufficient to start a 24 GiB pinned cache.
No application was stopped and no production launcher modified.
Evidence: graph-budget-512-vision-h1664/pairs.json.

R13 next: standalone native `tools/bench/d2d_submission_sm89.cu`
isolates the contiguous copy shape from the failed transfer fit.
35 shapes (1/4/8/32/64 MiB by 1/2/4/8/16/64/256 operations),
direct cudaMemcpyAsync vs captured graph with one node per copy.
21 alternating measured repetitions per path after five warmups.
Reports CPU submission, CUDA event and host completion wall medians
separately. Each path is independently byte-checked after clearing
the destination; no runtime transfer-model changes. Build and
two runs launched in isolation; inspect logs before claiming results.
Evidence: build-d2d-submission.log, d2d-submission-run{1,2}.csv
and .log. Graph execution is a diagnostic alternative, not yet
applicable to dynamic KV page addresses.


### D2D submission results

Native CUDA 13.4 SM89 build succeeded, both independent runs returned
PASS: 70 path/shape byte comparisons (140 total). All copy paths
verified the deterministic source bytes independently. Times below
are medians in microseconds (21 alternating samples per path):

| Payload / operations | Run | Direct CPU submit | Graph CPU submit | Direct event | Graph event |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 MiB / 256 | 1 | 1333.0 | 3.3 | 1568.768 | 275.424 |
| 1 MiB / 256 | 2 | 1323.7 | 3.1 | 1370.112 | 251.904 |
| 64 MiB / 8 | 1 | 31.5 | 3.0 | 130.976 | 128.000 |
| 64 MiB / 8 | 2 | 31.7 | 2.9 | 132.096 | 128.864 |
| 32 MiB / 2 | 1 | 7.3 | 3.0 | 23.552 | 22.528 |
| 32 MiB / 2 | 2 | 6.9 | 2.9 | 23.552 | 22.528 |
| 64 MiB / 1 | 1 | 3.4 | 2.9 | 135.168 | 135.840 |
| 64 MiB / 1 | 2 | 3.3 | 2.7 | 136.960 | 136.192 |

For 1 MiB / 256 copies graph replay cuts event duration by 82.44%
and 81.61%, and CPU submission by >99%. Across the 35 equally
weighted shapes median event change -52.38% and -51.73%, not a
model-level performance estimate. For 64 MiB / 8 the event gain
is only ~2.3-2.4%; CPU submission falls substantially but large
copy cost remains. Thus submission overhead is a meaningful
problem for many small D2D operations, but not a sufficient
explanation for the failed large-copy cost prediction. Different
data residency/cache effects may matter; old 64 MiB / 1 samples
were faster than this probe, so do not equate these independent
test configurations.

Graph capture/instantiate is outside the measured interval, source
and destination addresses are fixed, and each operation is contiguous.
Dynamic KV copies require variable source/destination page tables;
neither the measured graph savings nor byte tests prove safety or
speed for that path. Next compare a descriptor-driven batched D2D
copy implementation against the real fragmented KV plane/page
geometry, including overlap/alias validation, stream ordering and
independent reference output. No change to production copies or
calibration tolerance. No upstream or release changes.


## Twelfth handoff: dynamic page-copy kernel, opt-in integration

Inspected actual Qwen hybrid prefix/capture/materialization call sites.
Full cached pages are generally shared; D2D copies often copy a single
partial tail page across many planes. Prioritize that shape, not
just artificial multi-page transfer throughput.

`tools/bench/kv_copy_batch_sm89.cu` compares sequential CUDA copies
(2D for head-major), CUDA 13 cudaMemcpyBatchAsync (independent
linear segments, stream-ordered source access), and a by-value
descriptor fused vectorized CUDA kernel. Four synthetic geometries
(4 and 64 page-major planes, 2x8 head-major, 64 mixed-width
planes), 1/4/16 pages, changing indices. Distinct destinations,
no source/destination dependency, repeated source references allowed.
Reject self-copy, out-of-range, duplicate destination and chained
pairs before launch. Every path independently compared the entire
allocation (including source, padding and guards) against CPU
reference in five index variants. 180/180 full comparisons per
run, 360 total across two processes. Warmed, counterordered 21
samples per path. Synthetic layout uses separate page padding;
not an exact runtime pool or a cold-DRAM benchmark.

| Shape | Direct event us run1 / run2 | Native batch us | Fused us |
| --- | ---: | ---: | ---: |
| 4 planes, 1 page | 19.296 / 18.368 | 19.648 / 19.200 | 5.120 / 4.768 |
| 64 planes, 1 page (1 MiB) | 326.560 / 318.080 | 329.472 / 313.280 | 6.144 / 5.120 |
| 64 planes, 4 pages | 1393.344 / 1335.296 | 1305.600 / 1323.008 | 9.216 / 9.216 |
| 2x8 head-major, 1 page | 9.216 / 9.216 | 74.752 / 74.624 | 5.120 / 4.832 |
| 64 mixed planes, 1 page | 287.744 / 271.360 | 256.928 / 288.960 | 5.088 / 5.088 |

64-plane single-page host completion wall medians 335.7 / 326.0 us
direct and 11.5 / 10.9 us fused. These are isolated improvements,
not agent wall gains; cached working sets and CUDA submission
overhead dominate some shapes. Native batch API is not the selected
candidate, especially because flattening 2D copies hurts.

Integrated opt-in `NINFER_EXPERIMENTAL_KV_COPY_SM89=1` in the
actual DeviceKVPagePool::copy_page path. One-page only, 4..96
aligned planes, SM89, one rank and device, non-null stream,
no host-tier or residue-split pages. Uses real Tensor strides
and copies exactly the old PageMajor or HeadMajor byte ranges;
descriptors passed by value, no asynchronous borrowed host array.
Fallback before submission for unsupported geometry. Propagate
CUDA launch failures, do not replay a failed submission. Default
off; no public startup option, calibration schema or production
profile change. Existing transfer planner still counts nominal old
copy operations; must reconcile telemetry before a default change.
No cross-device or multi-page runtime implementation.

New native test uses real planned 64-plane mixed K/V geometry in
both layouts, randomized source bytes, execution table mapping,
validates rejected invalid last plane/self/out-of-range, explicit
helper launch and stream-ordered dependent second pool copy,
compares all plane bytes. Initial build failed because test
accessed private physical_index; fixed via public execution
table. First compiled test failed because row 1 was requested
from a one-row table; fixed row 0 and synchronized initialization.
Final native rebuild and flag-off/on runs launched. Inspect v3
logs for verdict, then model-level partial-tail COW, graph,
cancellation and scored replay before promotion. Original probe
compiled with an unused constant warning, removed constant.
Evidence: kv-copy-batch-run{1,2}.csv/.log,
build-kv-fused-integration{,-v2,-v3}.log,
kv-fused-native-{control,candidate}-v3.log.


Native v3 rebuild completed, both flag-off and flag-on
`ninfer_kv_cache_test` returned "Paged KV physical-container checks
passed". This includes explicit helper validation on real 64-plane
PageMajor/HeadMajor layouts and the chained pool copy. Selected
Python suite 55/55 passed. Actual model tests and runtime route
frequency/performance remain open. The installed RC2 server does
not contain this new code. Keep the environment option off until
model-level and graph/stream qualification is completed.


## Thirteenth handoff: real Huihui fused-copy correctness

All ten native hybrid-prefix real-model cases passed, matched
RK8V4/FP16 GDN and the Huihui 27B DFlash2 artifact. Five scenarios,
counterordered flag-off/on processes, experimental shared-prefill
arithmetic disabled. Each scenario uses its own native fixture
context/backend configuration; not all use DFlash2 or production
196K settings.

| Scenario | Off wall s | On wall s | Change |
| --- | ---: | ---: | ---: |
| restore-exact-dflash2 | 9.703 | 9.547 | -1.61% |
| turns-device-only | 3.828 | 3.844 | +0.42% |
| interleaved | 7.485 | 7.515 | +0.40% |
| full-pool | 5.610 | 5.500 | -1.96% |
| lease-park | 71.953 | 73.937 | +2.76% |

These are single process wall measurements including startup and
fixture work, not isolated tail-copy or agentic performance.
The lease-park result exceeds the 2% screening threshold once;
no reproducible regression or speedup established. Evidence:
kv-fused-native-model/results.json and ten per-case logs.

Added independent opt-in NINFER_KV_COPY_TRACE=1, emitting
[kv-copy] fused/direct planes=N order=page/head only for actual
non-self DeviceKVPagePool::copy_page submissions. No addresses,
prompt text or page IDs logged. Trace off by default; don't use
trace runs as performance evidence. No change to transfer cost
coefficients. The existing model assumes the old per-plane D2D
copy operation count, so route-specific work accounting remains
open before any default promotion.

Native rebuild with trace succeeded. Repeated all five scenarios
in counterordered flag-off/on trace processes (job pending).
First two restore-exact-dflash2 arms passed but did not yet show
a route invocation. Initial trace output confirms fused 64-plane
PageMajor calls in the subsequent workload. Full coverage counts
pending. Keep experimental flag off by default. Need exact
route coverage, targeted repeated uninstrumented timing, then
a newly built serving binary and scored replay before promotion.
Evidence: build-kv-fused-trace.log, kv-fused-native-model-trace/
and controller log.


## Fourteenth handoff: native trace completed; serving replay started

All ten additional native trace cases passed (20/20 total across
instrumented and uninstrumented model tests). Exact route counts
per control/candidate: restore-exact-dflash2 0/0, device-only turns
3/3, interleaved 0/0, full-pool 2/2, lease-park 1/1. Aggregate six
direct and six fused 64-plane PageMajor copies; no observed
candidate fallback. This establishes route coverage, but the
small number of copies limits expected end-to-end benefit.
The instrumented lease-park durations were 80.453/80.563 s;
they are not performance evidence (the serving CPU build was
also active during part of this trace run).

Built isolated portable SM89 serving target (17 build steps,
success). Executable reports
rtx4090-qwen-roadmap+rtx4090-v0.1.9-29-g37b6256c3.
No installed binary replacement.

Added fused_copy_replay.py and three tests. Reuses scored replay
and journal join with child-server-only environment overrides.
Same rebuilt launcher/runtime/kernel DLLs (SHA256 recorded),
explicit 196608 physical/logical KV, 8 GiB host cache, fixed
DFlash2 K7/N24, P4096, RK8V4, FP16 GDN, C1. One diagnostic trace
pair (not counted for timing), then three uninstrumented
counterordered pairs, matched seed within each pair. Reject
incorrect tasks, incomplete request joins, configuration or
aggregate token/workload counter mismatch, or fatal diagnostics.
Route screen requires nonzero fused calls and matching copy
counts in the diagnostic pair. If no copies occur, the workload
cannot qualify this optimization despite correct outputs.
Screen requires all three measured pairs within +2% wall time;
this does not alone establish a speedup or release approval.
58/58 selected Python regression tests passed.

Started isolated job; results pending under kv-fused-serving-replay/
and controller log. No production profile, scheduler coefficients
or GitHub changes. Next inspect route coverage and paired metrics;
if trace coverage is zero, add a targeted partial-tail fork
workload rather than claiming a performance gain.


## Fifteenth handoff: fused serving results and matched prefill screen

Same rebuilt serving executable, all four paired runs finished.
24/24 tasks and 128/128 requests joined; every arm had identical
aggregate counters: 3237 completion, 2205 thinking, 173540 computed
prefill, 269119 prefix hit, 4975 drafted / 2553 accepted,
240799744 restored host bytes, 683 engine decode rounds.
The diagnostic pair had 30 direct versus 30 fused 64-plane
PageMajor copies, no candidate fallback. Trace wall 77.4467081
vs 78.8945253 s, excluded from performance.

| Uninstrumented pair | Off s | On s | Change |
| --- | ---: | ---: | ---: |
| 0 | 80.0447607 | 80.7759477 | +0.91347% |
| 1 | 79.9934920 | 79.7121931 | -0.35165% |
| 2 | 79.3100812 | 80.2304885 | +1.16052% |

All three pass the +2% regression screen, median +0.91347%.
No demonstrated agentic speedup. Leave fused kernel opt-in,
do not promote on these results. Transfer model accounting and
graph/cancellation generalization still open. No need to pursue
microsecond tail-copy improvements before larger prefill costs.
Evidence: kv-fused-serving-replay/summary.json and pairs.json.

R04/R07 followup: prioritize prefill, since measured offline traces
spent ~78-82% summed GPU kernel duration in MMQ. Previous P1024/
2048/4096 screen was one synthetic pair on K5/RK4V4 and a different
build. Test P2048/4096/8192 on current rebuilt serving binary with
matched logical/physical 196608, fixed DFlash2 K7/N24, RK8V4,
FP16 GDN, C1, hybrid 8 GiB. Three rotating rounds of three scored
tasks per arm, same seed within each round. Only the chunk changes;
experimental fused-copy/shared-prefill flags explicitly off.
Measure task correctness and exact aggregate work-count matching
separately, report long-task wall time and total wall time. Record
workspace allocation, startup free VRAM and sampled board-free
minimum, SHA256 of serving binary/runtime/kernel DLL and launcher
/reference. 768 MiB startup and sampled free floor selected for
this screen, not an absolute safety guarantee. Failed candidates
are not retried. Baseline failure aborts. Physical capacity held
fixed to isolate chunk tradeoffs; automatic capacity at a wider
chunk may be lower, and production 24 GiB host cache still
unqualified due to available host memory (~16.2 GiB at handoff).

Added prefill_chunk_replay.py, three regression tests and optional
startup free floor + direct board memory.free sampling in the
shared scored-replay helper. 61/61 selected Python tests passed.
Actual isolated screen launched. Evidence: prefill-chunk-matched/
and controller log. No production changes or push. Do not select
P8192 without effective configuration, correctness, work and
headroom evidence.


## Sixteenth handoff: matched prefill results; full host-cache attempt

Three rotating P4096/P2048 pairs completed, and the first P8192
arm completed before its VRAM gate rejected further repetitions.
All 21/21 executed coding tasks and 112/112 requests passed.
P2048 and P8192 produced different reasoning/tool trajectories
from P4096, so the elapsed-time differences cannot be attributed
to isolated prefill throughput. Same server binary and explicit
196608 physical/logical KV capacity, RK8V4, K7/N24, C1, FP16 GDN,
8 GiB host cache.

| Chunk | Wall seconds, median (samples) | Min board free MiB | Workspace MiB |
| --- | ---: | ---: | ---: |
| 4096 | 74.5201 (3) | 1635 | 912.295 |
| 2048 | 102.0769 (3) | 2199 | 469.748 |
| 8192 | 106.5169 (1) | 573 | 1797.389 |

P2048 paired median wall +36.979%, long task +38.427%, with
258459 computed prefill tokens vs 173540, 15 vs 16 requests,
3024 vs 3237 completion tokens. P8192 computed 258659 prefill
tokens across 19 requests and 3040 completions; all three
tasks passed, but minimum sampled board free VRAM 573 MiB
violated the selected 768 MiB floor. No CUDA/invariant
diagnostics found in any executed arm. P8192 was not retried.
Retain P4096. Evidence: prefill-chunk-matched/rounds.json,
summary.json and per-arm metrics, journal and gpu.csv.

Free physical Windows RAM recovered to about 29 GiB; attempt
the previously blocked 24 GiB host-cache qualification.
Extend graph_budget_replay.py with candidate-only headroom
override, validation of actual startup KV headroom and
Windows GlobalMemoryStatusEx available physical memory checks.
For 24 GiB runs require host cache + 4096 MiB available before
starting each arm and >=2048 MiB immediately after startup.
These are screening gates, not guarantees of sufficient RAM
throughout inference. Two new regression tests, 63/63 selected
suite passed.

Started original frozen RC2 profile with 24 GiB host cache,
two counterbalanced pairs, control 960/1024 graph/headroom
versus 512/1664 candidate; actual long A/B/A branch replay
and scored coding requests, 196608 logical context, auto physical
KV, same model and compute flags. The first control start
successfully pinned 24.0 GiB in 2.1 s and reported 227008
physical KV tokens; first near-limit A request began.
A subsequent live Windows observation during that request
showed 1958700 KiB (~1.87 GiB) available, emphasizing pressure
of the full cache under this desktop load. Do not equate
successful startup with a safe sustained production default.
No production profile change, no application termination, no
parallel GPU work. Job pending. Evidence:
graph-budget-512-h1664-host24g/ and controller log.


## Seventeenth handoff: 24 GiB qualification completed; capped auto Host cache

All four 24 GiB starts succeeded. Both counterbalanced 960/1024
versus 512/1664 graph/headroom pairs completed. All 12 near-limit
requests and 12/12 scored tasks, 64/64 coding requests, six matched
output hashes, no fatal diagnostics. All four graph observations
within allowance. Coding workload counters matched across all arms.
Neither pair passed the combined +2% regression and headroom gate.

| Pair | Graph/headroom MiB | Physical KV | Min board free MiB | A / B / A-return s | Coding s | Available host RAM at readiness MiB |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| 0 | 960/1024 | 227008 | 374 | 80.625 / 60.953 / 2.406 | 73.135 | 2131.5 |
| 0 | 512/1664 | 219328 | 791 | 83.922 / 63.735 / 2.750 | 73.488 | 2124.9 |
| 1 | 512/1664 | 219328 | 919 | 82.094 / 62.187 / 2.672 | 79.527 | 2234.5 |
| 1 | 960/1024 | 227008 | 763 | 89.328 / 67.922 / 2.765 | 73.351 | 2241.6 |

Candidate raises worst sampled board-free VRAM by 417 MiB but
loses 7680 physical KV tokens and restores 2926290944 bytes on
A-return versus 2725750784 (extra 191.25 MiB). Each A-return
reuses 195583 tokens. Pair 0 candidate regresses long request wall
4.09/4.56/14.30%; pair 1 improves 8.10/8.44/3.36%. Coding changes
+0.48% and +8.42%, paired median +4.45%. No general speedup or
reproducible causal regression established from two noisy pairs;
release screen 0/2. Keep existing launcher unchanged. Successful
pinning is feasibility, not a sustained-memory safety guarantee.
Evidence: graph-budget-512-h1664-host24g/pairs.json, summary.json.
R01.5 no longer blocked for this bounded text replay; broader
production safety remains unqualified.

Existing native runtime already supports --host-cache-mib auto,
--host-cache-max-mib and --host-cache-reserve-mib. It sizes the
budget after weight loading, subtracts reserve plus configured
Vision media caches, and under Windows caps available memory by
WDDM pinnable budget when available. No need for a new runtime
allocator or untested policy.

New host_cache_policy_screen.py compares fixed 8192 MiB versus
auto capped 12288 MiB with 6144 MiB host reserve. Both use the
same previously screened 512/1664 GPU profile, frozen RC2,
RK8V4, K7/N24, P4096, FP16 GDN, C1 and 196608 logical context.
Two counterbalanced long A/B/A branch + coding pairs. Validate
actual resolved budget and require matching physical capacity,
greedy branch hashes, coding counters, prefill/reuse counts.
Require both arms >=768 MiB directly sampled board free VRAM,
valid graph observations, 4 GiB available host RAM at five
checkpoints and candidate <=2% wall regression on each workload.
The host checkpoint minimum is not a continuous minimum.
Pre-start guard requires requested cap plus 4 GiB available;
the auto arm aborts after startup/long requests if available
RAM falls below 4 GiB. Keep real 24 GiB evidence separate;
this is a capped policy comparison, not a proof of long-session
cache retention under arbitrary pressure. 74/74 selected Python
tests passed, including 11 new policy cases. Actual native job
started; evidence host-cache-auto12-vs8/ and controller log.
No application stopped, no production profile change or push.


## Eighteenth handoff: capped auto-cache aborted under host pressure

First fixed8/auto12 pair passed all declared gates. Same 219328
physical KV tokens; both long branch outputs and aggregate coding
work matched. A-return restored 2926290944 bytes in both arms.

| Arm | Resolved Host MiB | Minimum checkpoint free Host MiB | Minimum sampled board free MiB | A / B / A-return s | Coding s |
| --- | ---: | ---: | ---: | --- | ---: |
| fixed8 | 8192 | 18052.758 | 901 | 84.218 / 65.485 / 2.687 | 115.296 |
| auto12 | 12288 | 12704.098 | 1022 | 83.344 / 62.718 / 2.625 | 111.864 |

Coding wall -2.976% once; insufficient evidence for a speedup.
Second auto12 arm started with 28562 MiB available, resolved
12288 MiB, had 7699 MiB free at readiness, 9560 MiB after A,
then dropped below the 4096 MiB guard after B. Both A and B
completed in the server journal; A-return/coding and the second
control were not run. The old progress writer raised before
persisting the failing checkpoint, so its exact minimum is not
recoverable. Server cleanup completed. At inspection two
vmware-vmx processes held roughly 26.1 GiB of working set
combined. Do not attribute all host pressure to the server or
claim the VMs were the sole cause; do not stop them.
Auto sizing is startup-only, not an adaptive shrinking cache.
No general promotion; prefer fixed 8 GiB for further controlled
tests when sufficient RAM is available. Evidence:
host-cache-auto12-vs8/pairs.json, 1-auto12/progress.json,
1-auto12/server.log and controller log.
Preserve the failing RAM checkpoint before raising; emit a
structured aborted-pair result and summary instead of losing
the reason on exception.

R03/R15 followup: previous layer-zero GDN input/output split
diagnostics made mixer bytes equal, but post-FFN still differed.
Add diagnostic-only NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_FFN=1
inside the existing guarded dense single-device shared arithmetic
experiment, using each segment's own width and standalone FFN
arithmetic. No changes to the tolerance, production path or
packed attention/GDN. This deliberately sacrifices FFN packing to
localize the remaining discrepancy, not to claim a faster kernel.
Native rebuild launched, trace qualification pending. Test the
64,64,64,64 case with GDN input/output/FFN split, eager RK8V4,
FP16 GDN and unique trace directory. Analyze exact aligned layer
hashes and the unchanged logprob gate. If first difference moves
to full-attention layers, localize there before another arithmetic
proposal. Keep all experimental flags off in production.


## Nineteenth handoff: FFN split passes numerical gate; attention localization

Native 64/64/64/64 suffix RK8V4 eager test with experimental
GDN input/output and FFN split diagnostics passed. All four
selected tokens 248046, reused prefix 384 and computed suffix
64. Maximum readout/logprob changes by lane 0.0849018,
0.151052, 0.0720539, 0.150775; max 0.151052 vs 0.296021
with GDN input/output split only, below unchanged 0.26 gate.
This is one narrow diagnostic case, not a general numerical
or throughput qualification. Exact column fingerprints matched
through model layers 0,1,2. First divergence layer 3 mixer,
48/40/28/25 differing columns; 122 differing mixer/layer
stages per lane remain. FFN per-segment work sacrifices packing.
Evidence trace-gdn-in-out-ffn-64x4-rk8v4/analysis.json,
native.log and controller log.

Added separately opt-in NINFER_SHARED_PREFILL_ATTENTION_TRACE
(directory) for the first full attention layer, eager single-device
prefill with 9..256 columns; skip KV-only. Trace input, materialized
norm, Q/K/V, normalized rotated Q/K, gate (after join), attention,
gated output and residual. Refuse missing materialized norm rather
than label a fused input as its norm. Tensor hashes only, D2H
synchronization, not performance evidence. Layer number derived
from model layer types. Extend existing analyzer with mutually
exclusive --attention/--gdn and strict stage/column alignment.
75/75 selected Python regressions passed. Next run the same
split fixture in a new directory with both traces enabled.
No production path changes, no tolerance relaxation, no VM
shutdown. Remaining shared-prefill widths and graph mode
qualification still open.


## Twentieth handoff: first attention projection divergence

The instrumented eager RK8V4 64/64/64/64 fixture completed,
native status 0 and both trace analyzers passed. Same four
readout changes and selected token IDs as the FFN split case.
First full-attention layer (zero-based layer 3): exact input
and materialized norm hashes in all lanes. First mismatch in
query projection, 27/34/32/38 columns respectively. All nine
remaining traced stages differ, including K/V and gate, before
the causal attention kernel. Thus do not attribute the first
difference to RoPE, cache append or attention reduction.
The whole-layer trace reproduces the previous 48/40/28/25
mixer-column differences and 122 differing stages per lane.
Evidence trace-first-attention-64x4-rk8v4/attention-analysis.json,
layers-analysis.json, native.log and status.json.

Add two separate diagnostic-only switches under the existing
dense shared arithmetic guard:
NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_ATTENTION_PROJECTION
and NINFER_SHARED_PREFILL_DIAGNOSTIC_SPLIT_ATTENTION_OUTPUT.
Recompute Q/K/V/gate or residual projection per segment with
the standalone width and arithmetic scope. Preserve per-segment
causal attention, cache tables, positions and transaction logic;
do not change fused-input/vector activation routes or adapters.
Use scoped workspace and no borrowed temporary graph branch.
Output split applies only with no precomputed vector activation,
no residual partial and no loop output update. Both flags off
by default. This is diagnostic localization, not a faster
production path. Native rebuild plus two traced fixtures started:
QKV split alone versus QKV and output split, all previous GDN/FFN
diagnostic flags matched, original 0.26 logprob gate unchanged.
Pending evidence: build-attention-split.log,
trace-attention-split-controller.log and
trace-attention-split-{qkv,qkv-output}-64x4-rk8v4/.
No changes to installed executable, production profile or VMs.
75/75 selected Python regressions from prior handoff remain
the last established suite result pending rerun.


## Twenty-first handoff: byte-identical diagnostic reference and width matrix

Both new eager RK8V4 64/64/64/64 traced fixtures completed.
QKV-only split (previous GDN input/output and FFN splits also
enabled) passed the unchanged 0.26 readout gate; lane changes
0.226332, 0.101528, 0.0961542, 0.184348. Splitting QKV and
attention output as well gave four zero readout changes,
identical selected token 248046 and reused 384 / computed 64.
All traced columns matched the corresponding standalone columns
at all 64 layer input/mixer/output stages, and all eleven first
full-attention stages matched. Strict analyzers and native test
returned zero in both runs. Hash equality is evidence for this
fixture, not general equivalence of optimized packed arithmetic.
Separate-projection diagnostics intentionally give up projection
packing. Do not treat traced 10.484/9.843 s process wall times
as throughput measurements. Evidence:
trace-attention-split-{qkv,qkv-output}-64x4-rk8v4/{native.log,
layers-analysis.json,attention-analysis.json,status.json}.

Add a repeatable native shared_prefill_matrix.py correctness
driver. Eight suffix-width groups: 22/42, 23/42, 22/43, 9/64,
9/65, 9/24/25/27, 24/25/27/43, 64/64/64/64. Compare default
arithmetic vs the full split diagnostic reference, RK4V4/RK8V4,
graph-auto/eager, alternating control order across four mode
groups (64 native width cases). The two out-of-domain shapes
64 total and individual 65 are retained as fallback controls;
the six other shapes satisfy the width predicate but eligibility
alone does not prove the diagnostic path ran. Existing native
assertions enforce shared prefill, token IDs, prefix/suffix counts
and readout tolerance. The Python parser additionally rejects
missing/repeated/reordered cases, nonfinite deltas, duplicate
lanes and malformed width totals, and records native whole-arm
status separately from the per-case readout screen. Sanitize
inherited experimental/diagnostic/fixture flags, disable tracing,
check exclusive inference window and >=6 GiB free host RAM before
each arm. No production setting changes. Store test binary hash,
source revision and artifact identity metadata; the artifact
SHA256 is separately pinned in the original manifest.
Seven new parser/matrix tests; selected suite 82/82 passed.
Native matrix started against isolated rebuilt test bundle.
Results pending under shared-prefill-matrix-v1/ and controller
log. Native binary corresponds to the preceding implementation
build (dirty build identifier before its source was committed);
this handoff adds only test tooling and documentation. No
throughput claims, no release, no push, no VM termination.


## Twenty-second handoff: complete width matrix and isolated 65-column boundary

The 64-case native matrix completed all eight arms. Default
arithmetic readout passes: RK8V4 2/8 for each eager/graph-auto
arm; RK4V4 5/8 for each. Full split diagnostic passes 7/8 in
all four combinations. Aggregate readout passes 42/64
(14/32 control, 28/32 diagnostic). All eight native arms
returned 1 because the 9/65 case exceeds the unchanged 0.26
tolerance in both codecs. Graph-auto and eager gave identical
reported readouts; this does not prove a graph captured the
prefill body. Full split results by width:
| Widths | RK8V4 max delta | RK4V4 max delta |
| --- | ---: | ---: |
| 22/42 | 0.246109 | 0.145475 |
| 23/42 | 0 | 0 |
| 22/43 | 0 | 0 |
| 9/64 | 0 | 0 |
| 9/65 | 0.284739 | 0.266666 |
| 9/24/25/27 | 0 | 0 |
| 24/25/27/43 | 0 | 0 |
| 64/64/64/64 | 0 | 0 |

All 24 eligible diagnostic cases have zero readout delta.
The two excluded shapes preserve their established arithmetic:
22/42 (total 64) and 9/65 (one lane >64). The latter is a
pre-existing out-of-domain numerical failure, not a proven
regression from split diagnostics. Do not equate 42 readout
passes with 42 independently passed native executables.
Evidence: shared-prefill-matrix-v1/{results.json,summary.json,
*.log}.

Add separate NINFER_SHARED_PREFILL_DIAGNOSTIC_WIDTH65 flag
requiring exactly 9+65 (either order), all five split flags,
and the existing dense-model / state / sample / geometry
guard. No widening of the original experimental domain
without this explicit diagnostic reference. Use standalone
arithmetic scopes in already-separated GDN controls, input
and output projections so width 65 cannot accidentally
inherit the packed IQ1_M override. This is a localization
reference, not a new production policy. Add targeted
--width65-reference mode to shared_prefill_matrix.py and
a parser test. Selected Python tests 83/83 passed. Rebuild
and four targeted native cases pending, with prior matrix
unchanged as historical evidence. Need rerun the six
previously eligible cases on the new binary before claiming
parity after the scope changes. All flags remain off by
default. No production profile edits or push.


## Twenty-third handoff: boundary reference passes; GQA envelope screen

The native rebuild and four targeted width65 reference arms
completed successfully (RK8V4/RK4V4, eager/graph-auto).
Every lane selected token 248046, reused prefix 384, computed
9 or 65 as requested and reported zero logprob/readout delta.
All four native exit codes zero; original gate 0.26 unchanged.
Historical matrix max 0.284739 RK8V4 and 0.266666 RK4V4.
Evidence shared-prefill-width65-reference/{results.json,summary.json,
*.log}. This closes the targeted diagnostic boundary case, not
general optimized shared-prefill qualification. Six prior
eligible width groups have not yet been rerun on this binary
after the standalone scope changes. No change to production
guard or default. Return priority to C1 performance (R07/R14).

Artifact metadata confirms D256/H24/KV4, 16 full-attention layers.
Current split-capacity logic is already SM-count-aware on the
INT8 family, including rotated KV; the UDP one-wave proposal
cannot be imported wholesale. Default launcher has invariant
attention off. Measure the effect of envelope width on the
actual public append-and-attend Op before proposing a new
split policy. Existing flat readout graph experiment is still
opt-in; this synthetic test does not establish its real effective
serving envelopes.

Extended existing causal_softmax_attention_bench with the
documented but previously missing --envelope-max N, optional
--table-capacity N to hold physical mapping constant, and
--check-output for finite BF16 output and FNV-1a fingerprints
outside timing. Report effective bounds, padded table capacity,
resolved public route family, graph nodes, workspace and hash.
Reject envelope smaller than actual visible context and table
capacity smaller than envelope. Add focused EXCLUDE_FROM_ALL
native probe to avoid compiling unrelated benchmark objects.
New attention_envelope_screen.py compares exact visible
envelope versus [1,196608] at identical logical table capacity
196608, fragmented physical mapping, D256/H24/KV4,
RK8V4/RK4V4, B1, W1/4/8, five contexts (4096,8192,32768,
131072,195584), warm and cold graph, one call per graph,
wide hint, ungated attention, five warmup and 21 measured
samples. Two AB/BA pairs per codec (120 paired shape
observations). Check shape completeness, finite timings,
workspace bounds, fingerprints and route family; do not
infer numerical correctness from a route family match or hash
mismatch. Same hash is a synthetic parity screen, not an
independent FP64 oracle. Full-window broad arm is a stress
control, not an assertion that the production graph always
uses that maximum. Runtime not modified in this handoff.
Eight new parser tests; 91/91 selected regression tests passed
before adding the probe process to the exclusive-window check.
Native build and screen launched as one bounded job.
Evidence build-attention-envelope.log and
attention-envelope-screen/{config.json,results.json,*.csv,*.log}.
No production install/merge/push. Native compile and screen
pending; no performance claim yet.


## Twenty-fourth handoff: GQA envelope decision and lazy live N-gram proposals

The exact-vs-broad attention screen completed all 120 paired
shape observations. Both codecs have median exact-envelope wall
change 0.0%, also 0.0% restricted to matching hashes and route
families. 112/120 observations have matching finite BF16 output
fingerprints and public route family. All eight mismatches are
W8 at context 4096 (both cache temperatures, both repetitions,
both codecs). Exact vs broad workspace 6340608 vs 12681216 bytes,
two graph nodes both. RK8V4 cold 35.840/37.888 us in both repeats,
warm 32.768/36.864 us; RK4V4 cold 36.864/39.936 us, warm
34.784/37.888 and 34.496/37.888 us. These are isolated public-Op
measurements, not server improvements. No general envelope
change justified; the faster corner has different output and
needs an independent numerical oracle before any promotion.
Evidence attention-envelope-screen/{summary.json,results.json,
*.csv,*.command.json}. R07.1/R14 partial screen, not proof of
production graph envelope selection or a new split kernel.

R17 CPU follow-up: NgramProposer::propose previously built a
temporary growing vector for every eligible match. Keep the
best start, count and matched history length instead, scanning
the continuation for a boundary. Skip candidates with an equal
match length whose maximum possible continuation cannot beat
the existing winner. Materialize just the winner with a single
reserve, retaining the old preference for longer matches and
then longer nonempty continuation, and first-entry tie behavior.
No change to the hash, bucket order, ring lifetime, boundaries,
archive, proposal cap, admission rule or target verification.
This applies to the per-request live index only.

Native MSVC x64 /O2 same-process paired CPU screen, 4096 queries
per corpus, eight repetitions of each query set per timing
sample, 21 alternate-order pairs, three process runs. Queries
include zero budgets, misses, 4..64 history lengths, caps 26/63,
match thresholds 4/12; use 196608-token repeated repository
fixture, mixed fixture with control-token boundaries, random
corpus and 128-token/8-bucket wrapped collision fixture.

| Corpus | Old/new ns per query run 1 | Run 2 | Run 3 |
| --- | ---: | ---: | ---: |
| Repeated | 1895.975/221.976 | 1939.658/224.234 | 1805.698/227.609 |
| Mixed | 1260.553/212.097 | 1266.901/210.202 | 1205.472/209.525 |
| Random | 569.724/161.969 | 579.700/168.295 | 542.255/163.217 |
| Wrapped collisions | 52.505/36.374 | 52.332/36.572 | 50.012/37.457 |

Each run compares all match fields and exact tokens for both
propose and propose_for_round before timing. Timed checksums
match in every sample. Reconstructed old/candidate headers
and live implementation compared on 99,937 additional
mutating-ring queries (9,178 hits), with round admissions also
compared; zero mismatches. Existing standalone native CPU
test passed, including 62,370 round-boundary checks, pressure,
bulk/append parity, threaded build, and 13,708 independent
live-ring oracle proposals. Promote the lazy materialization
change in this development branch. Retain the reproducible
screen generator that reconstructs both variants from the
old or new source. Evidence ngram-lazy/{build.log,run1.csv,
run2.csv} and ngram-lazy-v2/{build.log,run.csv,test-build.log,
test.log}. These timings include checksum work and allocation
overhead, not GPU work; a multi-fold CPU microbenchmark gain
does not imply a comparable agent throughput gain. Full
engine build and real-model regression still required.
No production installation, push or release.


## Twenty-fifth handoff: N-gram real checks and ASCII NFC fast path

N-gram development source build completed 75/75 steps. The first
bundle command used a nonexistent ninfer_qwen3_5_ngram_proposer_test
name; corrected to ninfer_ngram_proposer_test and passed. Subsequent
isolated native real suite completed 5/5 exit zero: proposer, archive
CPU, lifecycle DFlash2 K7/N24 min12 INT8, thinking DFlash2 K7/N24
NVFP4, stop-chat DFlash2 N24 with its fixture defaults. Lifecycle
passed cancellation, queued isolation, abandoned handle recovery,
budgets 1..32, partial page and capacity tails, fresh_identity=1.
Thinking passed budget/injection and cached-repeat contracts, but
fresh_identity=0 (stronger optional strict diagnostic not run).
Stop-chat 7 cases, 6 partial, 392 accepted ngram tokens,
fresh_differences=0. No assertion of fresh/cached identity in all
fixtures or production RK8V4 full agent performance.
Evidence build-ngram-lazy-native.log, ngram-lazy-native-real/
results.json and per-case logs. Same development binary, no
installed launcher changes.

R17.4: existing NFC already recognizes ASCII boundaries one byte
at a time and sends only normalization-requiring spans to utf8proc.
Screen skipping complete 8-byte ASCII words with memcpy into
uint64_t and high-bit mask; preserve the last ASCII boundary
so the next combining mark can still compose with its starter.
Never read beyond string length. Non-ASCII decoder, UTF-8 validation,
normalizer flags and composition semantics unchanged.

Native MSVC x64 /O2 differential against original and one-pass
utf8proc oracle: 30,880 boundary/random inputs per run, including
invalid sequences, Hangul, combining marks, embedded NUL via random
byte generation. Two counterordered timing runs, 21 samples each,
same output checked inside every measured call.

| Input | Old/new us run 1 | Run 2 |
| --- | ---: | ---: |
| 29 B ASCII | 0.0367432/0.028125 | 0.0355713/0.0282715 |
| 466944 B ASCII | 293.853/134.053 | 289.375/132.859 |
| 409600 B mixed | 1649.64/1497.97 | 1671.79/1512.54 |
| 106496 B Unicode dense | 787.125/789.847 | 779.259/784.134 |

Long ASCII normalization about 2.18x, mixed about 9-10% less
wall, Unicode dense <1% overhead in these runs. This is a
normalization-only measurement, not full tokenizer or agent TTFT.
Promote the exact screened word-skip in src/text/unicode.cpp.
Extend existing test_nfc with 3400 fixed word-boundary cases
and 160 malformed-byte placement cases in addition to its
100000 randomized oracle cases and existing fixed tests.
Standalone native test compiled and passed on actual changed
source. Reproducible old/candidate generator and benchmark in
tools/bench/prepare_nfc_ascii_screen.py and nfc_ascii_screen.cpp.
Evidence nfc-ascii-screen/{build.log,run1.csv,run2.csv,test-build.log,
test.log}. Full bundle rebuild and frontend regression pending.
N-gram real suite and NFC timings were not run concurrently.
No production installation, push, merge or release.


## Twenty-sixth handoff: frontend qualification and combined build replay

NFC development build completed 9/9 native steps, source
ccbad68f8. Targeted CTest: 6 passed, 1 skipped, 0 failed.
Passed NFC (including extended independent utf8proc oracle),
live ngram proposer, Qwen3.5, Flint, DeepSeek and Inkling
frontends. Real-vocabulary bad-words tokenizer fixture skipped
because NINFER_BAD_WORDS_TOKENIZER was not configured; do not
count this as a pass. Evidence build-nfc-ascii-native.log and
nfc-ascii-native-regression.log.

Begin combined R22 screening against the frozen installed RC2
executable, without changing its installation. Rebuild the isolated
portable ninfer-serve target and runtime DLL from current source;
the prior test-bundle rebuild alone did not refresh the serving
DLL. New roadmap_build_replay.py uses the same fixed DFlash2 K7,
N24/min12, RK8V4, FP16 GDN, P4096, C1, explicit physical/logical
196608, fixed 8192 MiB host profile. No experimental KV copy or
shared-prefill arithmetic; preserve the original launcher JSON.
Three counterordered pairs, same seed within each pair, scored
read/mixed/long tasks and native request-journal joins. Record
exe/runtime/kernel SHA256 before execution and recheck each arm.
Validate effective engine settings, cache policy and sampling
defaults, all task scores, request completion, aggregate token/
prefill/speculation counters, no fatal diagnostics, startup and
sampled board-free >=768 MiB. Pre-arm host guard cache+4 GiB;
not a continuous RAM safety guarantee. Report functional pairs,
matched safe pairs and <=2% wall regression screen separately.
Matching aggregate counters is not proof of token-by-token
identity; differing workload is not an isolated throughput
comparison. This is a combined build comparison, not attribution
of effects to either new CPU optimization and not the full
live Qwen CLI or 15-minute release replay.
Ten additional Python tests; selected suite 101/101 passed.
Native serving build and 3-pair replay launched as one bounded
job. Pending evidence build-roadmap-combined-serve.log and
combined-rc2-vs-roadmap/{config.json,pairs.json,summary.json,
per-arm logs}. No merge/push, installed profile changes, or
release. Broader release qualifications still open.


## Twenty-seventh handoff: combined RC2 results and frozen Wavecut comparator

All three combined-build pairs completed at matched effective
settings, fixed 196608 physical/logical KV, 8 GiB host cache,
RK8V4, K7/N24/min12, P4096, C1 and FP16 GDN. Experimental
paths off. 18/18 scored tasks and 96/96 requests complete,
no fatal diagnostics, all aggregate work counters matched,
minimum board free >=1333 MiB across all six arms.

| Pair | RC2 wall s | Roadmap wall s | Paired change | RC2 / roadmap min board-free MiB |
| --- | ---: | ---: | ---: | ---: |
| 0 | 78.4039003 | 83.7716171 | +6.84624% | 1565/1339 |
| 1 | 82.2629588 | 81.7711552 | -0.59784% | 1373/1427 |
| 2 | 79.7922519 | 79.6393679 | -0.19160% | 1333/1530 |

Functional/matched-safe 3/3, performance screen 2/3.
Median paired -0.19160%, not a meaningful overall speedup.
First pair long task 75.545962 -> 81.0686406 s; read and
mixed tasks actually improved in that pair. Cannot establish
the cause of the outlying long task from three pairs. No
regression-gate relaxation; no default or release promotion.
The aggregate work totals do not establish token identity.
Evidence combined-rc2-vs-roadmap/{config.json,pairs.json,
summary.json,per-arm metrics.json and journals}.

Extend the same driver with optional explicit --control
executable, leaving the frozen launcher argument template
unchanged. Use previously downloaded official Wavecut
2026-12-02.1+d5af4f3 (not claimed current upstream HEAD),
under references/wavecut/extracted/
ninfer-windows-x64-cuda13.4-sm75-80-86-89-120a-d5af4f38be41.
Verified launcher SHA256 bae6ef934647cc1e3433914f8b6adcfb7d9bb51784d2b40a4f0b11c1f5cd381d
matches earlier live CLI metadata. Runtime/kernel fingerprints
recorded and rechecked by driver. Same 3 paired scored replay
and strict gates, no profile edits. Job started; results
pending in combined-wavecut-vs-roadmap/. This compares the
pinned available release, not today's latest source. Prior
RC2 and Wavecut live CLI results are separate evidence.
Remaining R22: longer matched actual CLI sessions, real
near-limit and vision comparison on combined build, reproduce
RC2 first-pair long regression or characterize variance;
R17/R07 further measurable opportunities and final release
qualification remain open. No merge/push/install.


## Twenty-eighth handoff: Wavecut comparison and matched prefill profiling

Frozen Wavecut d5af4f38be41 comparison finished 3/3
functional pairs, 18/18 scored tasks, 96/96 requests.
Settings matched, no fatal diagnostics, minimum sampled
board-free >=1249 MiB. All pairs fail matched-work screen:
Wavecut restores 120399872 host bytes, development restores
240799744. Other aggregate counters identical. Paired wall
changes +0.53511%, -1.32792%, +7.26271%; median +0.53511%,
not a matched-work performance result. Control/candidate
wall times 77.8624854/78.2791356, 78.3364265/77.2961849,
79.2665456/85.0234449 seconds. Both restore a recurrent
image for request 13 (745 prompt tokens, shared stable prefix);
the fork additionally restores one image for request 3
(533 prompt tokens, shared stable prefix), reproducibly
in all three pairs. No evidence that this small state
restore causes the multi-second outliers in long tasks.
Evidence combined-wavecut-vs-roadmap/{pairs.json,
summary.json,per-arm journals}.

Source comparison with d5af4f38be41 confirms identical
restore-byte accounting in hybrid_program.cpp. Fork
a89031117 deliberately preserves recovery points until
replacement publication. Wavecut supersedes resume/tap
before acquisition or publication in several paths.
Keep the fork's safety invariant, covered by
test_replacement_reserves_before_supersession. The different
retirement/admission policies are a plausible explanation
for the different residency/restore behavior, not a
controlled causal attribution. Do not revert recovery
protection simply to match a restore counter.

Journal phase totals: RC2 pair0 prefill 61.329 ->65.3253 s,
decode 16.8701 ->18.1554 s; Wavecut pair2 prefill
61.8611 ->63.764 s, decode 17.0467 ->17.6914 s. Other
pairs fluctuate. Long task accounts for the main wall-time
outliers; phase totals are not sufficient to attribute
scheduler, clocks, or kernel cause. Prior 32K RC2 profile
shows prefill GPU active 9133.956/9166.220 ms; large MMQ
kernel contribution. R04/R07 follow-up: compare current
build vs RC2 on identical cold prefill at 32768 and
131072 input tokens, 512 decode tokens, one warmup, one
measured repetition, fixed 196608 max context, P4096,
RK8V4, FP16, K7/N24/min12. Existing native ninfer_bench
disables context cache; no serving/host restore confound.
Use Nsight Systems 2026.5.1, CUDA profiler API capture
boundary, CUDA/NVTX trace, graph node granularity, no CPU
sampling/context switches. Counterorder by context.
Profile timings are diagnostic only, not a throughput
release gate, and generated-token identity is not proven.

Add bench/agentic_ab/profile_prefill_pair.py to record
binary/runtime/kernel and corpus hashes, commands, full
reports and phase breakdowns, interval unions clipped to
measured NVTX range, idle gaps and per-kernel summed overlap
(separate from union), with 6 GiB host and exclusive
inference window checks. Three parser tests, selected
Python regressions 104/104. Existing RC2 32K trace verified
against earlier phase summary. Native product benchmark
build and four profile runs launched in bounded job.
Pending build-prefill-profile.log and prefill-profile-pair/
results.json, SQLite traces, benchmark JSON and logs.
No runtime edits, no production changes, no release.


## Twenty-ninth handoff: long-context profile and Ada prompt CTA screen

All four Nsight profiles completed, identical input geometry,
warmup and profiler capture boundary. Evidence prefill-profile-pair/
results.json and per-arm SQLite/report/log files.
| Input | RC2 prefill ms | Roadmap prefill ms | RC2 idle ms | Roadmap idle ms |
| --- | ---: | ---: | ---: | ---: |
| 32768 | 10091.915 | 9933.656 | 41.438 | 39.136 |
| 131072 | 50492.124 | 50216.870 | 151.160 | 152.571 |
Measured total 11009.93/10744.55 ms at 32K and
51594.44/51284.36 ms at 128K. Single profiled repetitions,
not an uninstrumented repeatable speed result. At 128K,
the packed-value INT8 fast prompt kernel (D256, GQA6,
4 KV heads, 8 warps, unsplit) is the largest individual
kernel: 481 calls, 14309.12/14181.09 ms summed prefill
overlap. About 28.24% of candidate prefill; at 32K the
same kernel is only 919.52 ms. GPU idle fraction 0.304%
at 128K. Prior 3090-derived prompt plan chooses 4 or 8
warps using an SM-aware sweep model; no Ada-specific
measurement at P4096 long contexts yet in this roadmap.
Do not infer that smaller CTAs are faster from register
pressure alone.

Add experimental NINFER_EXPERIMENTAL_PROMPT_SM89_WARPS=4|8
in prompt.cpp, restricted to SM89, RK8V4, width >=1024,
existing wide-launch-capable fast prompt, and splits==1.
Uses existing compiled kernels only; no arithmetic or
workspace reservation changes, no split or verification
override. Default 0 retains plan. Optional
NINFER_PROMPT_WARP_TRACE=1 records actual launch shape
and visible keys. New prompt_warp_screen.py uses public
append Op, D256/H24/KV4, B1 W4096, prior contexts
0/28672/61440/126976/192512 (up to visible196608),
same physical capacity196608, fragmented cache mapping,
cold graph, fast prompt requested, splits explicitly off
for all arms. Three counterordered 0/4/8 arms per round
(three rounds), 3 warmups/11 measured calls per shape,
trace actual dispatch, finite BF16 hashes and timing.
Trace only on host launch/capture path, not graph replay.
A hash match is synthetic parity, not a full numerical
oracle or real-model qualification. The controlled
unsplit experiment does not justify changing the
general production split planner. Three new parser
tests; selected suite 107/107 passed. Native rebuild
and screen pending. No production profile or install
changes, no release.


## Thirtieth handoff: unsplit CTA screen and packed-value nibble candidate

The SM89 prompt-warp screen finished all three counterordered
rounds (45 measurements across 0/4/8 arms, five contexts).
All 15 context/round triplets produced identical output hashes.
Auto selected 8 warps in every observed launch. Four-warp
median paired changes versus auto: +29.066%, +21.047%,
+21.723%, +21.104%, +21.796% at 4096/32768/65536/131072/
196608 visible keys. Forced eight-warp changes -0.630%,
+0.218%, +0.107%, +1.052%, +3.192% despite the same shape,
demonstrating measurement variance. Keep original planner.
These are unsplit RK8V4 B1 W4096 public-op cold graph
measurements, not a split-policy or model throughput claim.
Evidence prompt-warp-screen/{summary.json,results.json,
*.csv,*.log}. Native build 3/3 passed.

Screen a separate packed INT4 PV fragment conversion
candidate. Existing signed nibble expansion biases each
nibble with XOR 8 and extracts four separate low-mantissa
pairs. For the upper nibble in each byte pair, use its
unshifted mantissa: (1024+16*b)/16-72 = b-8, exactly
representable in FP16. Keep the final represented-scale
multiply separate and do not alter QK, softmax, FP16 PV
accumulation, tile rescaling, page order or kernel shape.
Generate only a renamed copy of the live kernel with
its two packed PV decode calls replaced; original source
remains unchanged. Standalone SM89 CUDA probe compares
all 16 signed nibble values and all 63488 finite FP16
scale bit patterns (1015808 inputs, paired positive/
negative scales, four output fragments). Then compare
every BF16 output element, reject nonfinite results, with
actual eight-warp unsplit D256/H24/KV4 fast prompt kernels
and identical randomized packed cache bytes and BF16 Q.
Include non-page-aligned width/context and large V scale
fixtures exercising overflow protection. Time W4096 at
prior contexts 0,28672,126976,192512 using 3 warmups,
15 alternating event-time pairs in each of two processes.
The direct-kernel probe does not include append or serving.
No independent model oracle implied by matched hashes.
Build and both runs launched; results pending under
prompt-nibble/{build.log,run1.csv,run2.csv}. No runtime
integration or speed claim until the screen is evaluated.
No production installation, push or release.


### Completed nibble screen decision

CUDA SM89 build and both independent process runs passed.
Each run compared 1015808 finite-scale/nibble inputs with
four packed half2 fragments and zero mismatches; 103827456
BF16 output elements per run across seven real-kernel shapes
matched exactly and were finite, including nonaligned and
overflow-rescaling fixtures. Both compiled kernels use 255
registers, one barrier resource, zero stack/spill bytes.
Direct-kernel median event milliseconds (old/candidate):
| Visible keys | Run 1 | Run 2 |
| --- | ---: | ---: |
| 4096 | 1.01581/1.01376 | 0.954368/0.941056 |
| 32768 | 13.8168/13.4810 | 13.5117/13.6448 |
| 131072 | 58.7581/58.6596 | 58.4448/58.2019 |
| 196608 | 87.9729/87.5090 | 90.7356/90.3299 |

The candidate is approximately 0.17-0.42% faster at 128K
and 0.45-0.53% faster at 192K; the 32K sign changes between
runs. No reproducible >=5% operator speedup and no register
pressure reduction. Reject production integration; keep the
reproducible generator and probe as evidence. Next long
prefill screen should investigate register live ranges,
pipeline/tiling, or split scheduling rather than more small
nibble instruction substitutions. No runtime edits in this
handoff. All prior Python regression results remain valid;
no new Python suite result claimed here.


## Thirty-first handoff: prompt pipeline resource screen and hardware counters

Generate SM89-only four- and eight-warp single-stage
copies of the current packed RK8V4 fast prompt kernel.
No production source edit. Original two-stage eight-warp
kernel is control. All kernel arithmetic and operation
order per row retained; generated candidate changes only
name and shape alias. Reuse randomized packed cache,
nonaligned boundary/overflow-scale fixtures and event
timing from nibble screen. Record cudaFuncGetAttributes
and cudaOccupancyMaxActiveBlocksPerMultiprocessor, 3 warmups,
15 alternating event samples; two separate processes.
Both processes completed all 14 parity cases (28 total),
all output elements finite and bit-identical.
| Shape | Registers/thread | Dynamic shared B | Max active blocks/SM | Local B/thread |
| --- | ---: | ---: | ---: | ---: |
| 8 warp, two-stage | 255 | 84992 | 1 | 0 |
| 4 warp, one-stage | 255 | 42496 | 2 | 0 |
| 8 warp, one-stage | 255 | 58880 | 1 | 0 |

Two four-warp resident blocks yield the same theoretical
eight resident warps as one eight-warp block, not doubled
warp occupancy. This is a CUDA occupancy API estimate,
not achieved occupancy. Timing medians ms, separate
matched control for each candidate:
| Visible keys | 4w control/candidate run 1 | run 2 | 8w control/candidate run 1 | run 2 |
| --- | ---: | ---: | ---: | ---: |
| 4096 | 1.01478/1.01581 | 0.953344/0.971392 | 1.37523/1.08726 | 0.954368/1.02179 |
| 32768 | 15.4102/15.4614 | 15.5483/15.9875 | 14.9678/16.1901 | 15.3098/16.7363 |
| 131072 | 65.8852/68.9664 | 65.1489/67.8103 | 64.8878/71.0859 | 64.0317/69.0780 |
| 196608 | 91.3162/96.7955 | 91.2425/96.8049 | 90.6721/98.7402 | 98.1463/106.435 |

Single-stage four-warp narrows the prior four-warp
disadvantage, but remains about 4-6% slower at long
contexts. Eight-warp single-stage slower at long context;
short-context run1 improvement not replicated. No register
reduction. Retain original two-stage schedule, no
integration. Do not compare absolute timings across
different test runs as a controlled speedup. Evidence
prompt-pipeline/{build.log,run1.csv,run2.csv,generated source}.
Generator validates original source anchors; four new
tests check exact reconstruction, launch shape and source
drift rejection. Selected suite 111/111 passed.

Next diagnostic profile_prompt_kernel.py launches
Nsight Compute 2026.3.1 against the existing public
attention probe. Fixed D256/H24/KV4 RK8V4 B1 W4096,
visible 4096 and 131072, physical capacity196608,
fragmented cache, eager cold append, fast prompt,
unsplit, verified eight-warp trace. Capture only
one matching kernel after warmup and cudaProfilerStart.
Collect LaunchStats, Occupancy, SpeedOfLight,
SchedulerStats, WarpStateStats, MemoryWorkloadAnalysis.
No clock locking or power change; kernel replay with
cache-control all. Replay duration not a throughput
measurement. Export full NCU reports and metric CSV;
job launched, results pending in prompt-ncu/ and
prompt-ncu.log. No runtime edits, production install,
merge, push or release.

NCU short-context capture succeeded (16 replay passes,
verified 8w/1 split). The first driver stopped during export
discovery because this NCU version writes compressed
.ncu-repz instead of .ncu-rep. Accept exactly one of either
extension, preserving the initial report. Restart the
two-context counter screen in fresh prompt-ncu-v2/ and
prompt-ncu-v2.log. Native metrics evaluation is still
pending; no performance conclusions from that capture.

Corrected NCU run completed both captures and CSV imports
(61 and 60 rows). Actual 8w/unsplit dispatch verified.
| Counter | 4096 visible | 131072 visible |
| --- | ---: | ---: |
| Achieved occupancy | 16.49% | 16.66% |
| Active warps per SM | 7.91 | 8.00 |
| SM throughput | 54.24% | 59.40% |
| DRAM throughput | 9.66% | 5.13% |
| L2 hit rate | 92.43% | 94.87% |
| No eligible warp | 46.85% | 38.67% |
| Eligible warps/scheduler | 0.74 | 0.87 |
| Local/shared spills | 0/0 | 0/0 |
| Block limit registers/shared | 1/1 | 1/1 |
This indicates limited warp-level latency hiding rather
than saturation of external DRAM. Register and shared
limits both bind; reducing only shared memory did not
increase resident warps. NCU SM throughput is not tensor
pipe utilization specifically. Detailed per-reason stall
breakdown was not present in the exported details rows.
SM/DRAM frequencies differed (2.51/11.49 vs 2.13/9.27 GHz);
do not compare NCU durations as throughput. Next candidate
needs an actual reduction in live accumulator/fragment
registers together with viable shared-memory footprint,
or a different CTA/warp scheduling strategy; no speedup
claim. Full evidence prompt-ncu-v2/{results.json,*.ncu-repz,
*-details.csv,*.command.json,*.log}.


## Thirty-second handoff: packed prompt register live-range screen

Generate three SM89 diagnostic copies of the live fast
prompt kernel, retaining eight warps, two stages, existing
tile order, FP32 output accumulators and represented
FP16 scaling. Variant 1 reverses QK group/score-tile
nesting: accumulate four score values at a time, loading
Q fragments inside each score tile; preserves each
score's G64 accumulation order. Variant 2 decodes the
two packed PV fragments on demand for each output tile
instead of producing both four-element fragment arrays
before MMA. Variant 3 combines these changes. Neither
change reduces the persistent 128 FP32 output values
per lane; this tests transient live ranges, not a new
accumulator decomposition or an occupancy breakthrough.

Reuse the qualified direct-kernel probe and resource
reporting: D256/H24/KV4 RK8V4, nonaligned and overflow
scale cases, W4096 with visible 4096/32768/131072/196608,
three warmups and fifteen alternating event-time pairs
per variant/context, two process runs. Candidate and
control use identical dynamic shared memory (84992 B).
Native build succeeded. First process preliminary
results: all three variants remain at 255 registers,
one resident block per SM; variants 1 and 3 introduce
40 B local memory per thread, versus zero for control
and variant 2. First-run 128K event medians control/
candidate 63.1009/68.5005 ms (1), 61.6755/62.0544 ms (2),
63.2136/68.0888 ms (3). No demonstrated speedup or
register-pressure reduction. Full two-run parity and
timing decision pending. Evidence prompt-live-range/
{build.log,run1.csv,run2.csv,generated source}.
Two new source-generation tests; selected suite 113/113
passed. No runtime edits or production changes.


### Completed live-range screen and combined vision qualification

Both independent runs completed all 21 cases each, 42/42
finite bit-exact BF16 comparisons. All variants retain
255 registers/thread, 84992 B shared, one resident block.
PTXAS variants 1 and 3: 40 B stack, 44 B spill stores,
56 B spill loads; variant 2 and control have no local
storage or spills. At 128K, control/candidate median
event ms:
| Variant | Run 1 | Run 2 |
| --- | ---: | ---: |
| 1 QK | 63.1009/68.5005 | 60.6247/65.6312 |
| 2 PV | 61.6755/62.0544 | 60.7088/60.0730 |
| 3 both | 63.2136/68.0888 | 60.2839/64.7595 |
At 196608 visible, variant 2 90.6424/90.3004 and
91.2241/91.0100 ms; no >=5% reproducible gain.
Reject all three. No actual reduction in persistent
accumulator footprint and no runtime promotion.
Stop this sequence of small prompt-kernel changes;
larger algorithmic decomposition remains open.

R22 mixed text/vision combined build qualification:
extend graph_budget_vision.run with optional explicit
physical capacity and server environment, preserving
its original automatic capacity default. New
combined_vision_replay.py compares frozen RC2 with
reconstructed isolated current serving binary at
identical physical/logical 196608 tokens, fixed 8 GiB
host, original graph allowance, RK8V4, FP16, K7/N24,
P4096, C1, experimental flags removed. Two AB/BA pairs,
each arm 195584+1024 greedy text, 512/FHD/4K color
images, same text again. Require exact token hashes
and client/server token counts, matching image content
and usage, executed overlay windows, no fatal errors,
matched fixed KV capacity and sampled board-free
>=768 MiB for both. Startup/host guard cache+4 GiB;
not continuous RAM monitoring. Explicit-capacity graph
measurement can be absent, so don't use auto graph
allowance observation as a functional gate. Functional
screen only, not a speedup or auto-KV release claim.
Nine new tests, selected suite 122/122 passed.
Serving target rebuild and native two-pair job started.
Pending build-combined-vision.log and
combined-vision-fixed196k/{config.json,pairs.json,
summary.json,per-arm results}. No merge/push/install.


## Thirty-third handoff: exact-capacity vision admission failure

Initial combined fixed196k vision screen stopped on the frozen
RC2 control, before candidate startup. This is a functional
failure, not a timing regression. Explicit physical/logical
196608 tokens, 3072 pages, 8 GiB host cache, default 960 MiB
graph allowance, 3 cached device states plus active lane.
Startup free 2.15 GiB. First request 195584+1024 completed in
87.563 s (85.100 s prefill), SHA256
939ed8966d268ee0f7f37afdde8b08fac1b38c97b525a93d12755e9d48827c7b.
All three images correct (RED/GREEN/BLUE; 285/2069/8189 prompt
tokens). The 4K overlay used one exclusive window,
603979776 evicted weight bytes and 295719424 staged bytes.
Request 5 failed immediately, HTTP 429; terminal journal
error "context cache exhausted: an idle Engine found no placement".
At the preceding throughput snapshot host used 6173294592
bytes of 8589803520, 2940 device blocks and 167 evicted
blocks, 1 active device KV lease page. This snapshot was
taken during image prefill, not exactly at failed admission.
No inference of insufficient physical VRAM from 429 alone.

Prior auto-capacity mixed vision screens had extra physical
KV pages and passed. Exact-capacity derived-output full-pool
native fixture is not equivalent to this explicit-output,
media-interleaved workload. Keep fixed-capacity failure
visible; do not silently increase capacity, reduce output,
retry at another seed, or revert cache publication safety.

Improve graph_budget_vision.run: persist first text result
immediately, capture HTTPError status and response body
(max 16 KiB), preserve partial evidence, terminate child
processes, retain monitor and fatal diagnostics. Combined
driver preserves HTTP failure as failed arm rather than
skipping comparator, supports candidate-first order.
New unit case confirms failure cannot qualify; selected
suite 123/123 passed.

Add targeted native scenario full-pool-vision-return:
4096 physical/logical, 3840 raw input + 256 explicit output,
DFlash2 K7/N24/min12, 1 GiB host, 3 device snapshots,
three different image sizes 256/512/1024, then repeat raw
input and compare exact generated token IDs. This is a
reduced candidate reproducer, not a proven equivalent
of the 196K failure. Excluded from all until qualified.
Native rebuild and reduced scenario followed by one
candidate-first exact196K pair launched serially; reduced
test exit status reported even if it fails. Evidence
build-full-pool-vision-return.log, full-pool-vision-return.log,
combined-vision-fixed196k-v2.log and per-arm results.
Original failure retained in combined-vision-fixed196k/.
No cache policy fix yet. Release remains blocked on this
functional qualification; production auto-capacity profile
unchanged. No push/merge/release.


## Thirty-fourth handoff: idle slot-tail admission reclamation

Both original RC2 and combined development build failed exact
196608-capacity vision return with HTTP429/no placement.
All preceding text/image requests completed. Reduced native
4096-capacity fixture also failed after all three media requests.
Trace before fix: returning 3840 prompt + 256 output needs
64 pages at root, free1+ordinary evictable60=61 after transfer
drain. A reusable frontier3200 (50 full pages, 12 Host-only)
requires26 new pages; free1+60-38=23 available. Three slot-owned
snapshot tails excluded from page LRU account for the shortfall.
Evidence combined-vision-fixed196k-v2/ and
full-pool-vision-return.log, full-pool-vision-trace.log.

Add explicit last-resort admission-only reclamation of idle
snapshot-slot tails. PrefixCacheIndex::reclaimable_slot_tails
counts unpinned resident tails of owned slots, excludes selected
resume ref and filling Host copies. reclaim_slot_tail prefers
complete Host-backed owners (release Device image and tail,
preserve Host image/tail), then superseded otherwise unbacked,
then other idle owners by priority. In image-only Host mode
a tail without Host backing cannot preserve a usable snapshot;
remove whole snapshot only when necessary. Never evict pinned
owners. Existing ordinary LRU and checkpoint capture policy
unchanged. Correct fits subtraction: a selected slot-owned
tail was never counted by ordinary LRU and must not be
subtracted from it. Check ordinary capacity first, then extra
reclaimable slots. Staging pins selected path and snapshot
before eviction, drains transfers before emergency reclamation.
The new path may sacrifice idle unbacked checkpoints under
real admission pressure; not a global new eviction policy.
Optional NINFER_HYBRID_ADMISSION_TRACE=1 emits fit counts.

Index unit fixture verifies normal LRU excludes slot-owned
tails, selected/pinned exclusion, backed snapshot preservation,
unbacked removal, in-flight Host protection, post-fill demotion
and index invariants. Native build 36/36 complete,
ninfer_prefix_cache_index_test PASS. Reduced real-model
full-pool-vision-return now PASS: final quote frontier3200,
restored12, free1, evictable60, on_path38, need26, slot_tails3.
3200 reused and all256 generated tokens exactly equal first
request. Native follow-up full-pool and restore-exact-dflash2
and one candidate-first 196K vision pair launched serially
in job_e076438267f7. Pending slot-tail-full-pool.log,
slot-tail-restore-exact.log, slot-tail-vision196k.log and
slot-tail-vision196k/{pairs.json,summary.json,per-arm results}.
The combined pair is expected to remain a failed comparison
if RC2 still fails; evaluate candidate's individual correctness,
cold/return exact hashes, cache reuse, board reserve and
terminal journal independently. No claim of 196K fix until
that evidence. No installed launcher changes, push or release.


## Thirty-fifth handoff: full 196K admission fix confirmed

Corrected candidate completed all five requests at exactly
196608 physical/logical KV tokens, fixed 8192 MiB Host cache,
same RK8V4/FP16/K7/N24/P4096 settings and experimental paths off.
Initial text 81.859 s; 512/FHD/4K images 0.391/0.875/4.063 s,
correct RED/GREEN/BLUE with all three overlay windows executed.
Return text 6.609 s, 188416 reused of 195584 prompt tokens
(96.3351%), 7168 computed, 188917760 restored Host bytes.
Both 1024-token output SHA256 values match the frozen RC2 cold
reference 939ed8966d268ee0f7f37afdde8b08fac1b38c97b525a93d12755e9d48827c7b.
Cold and return both draft1012/accepted980. All five terminal
journal records joined, client/server token counts exact.
Minimum sampled board free1692 MiB, startup free2237.449 MiB,
measured graph192.9375 within960 MiB allowance, no fatal
diagnostics. One successful full-capacity candidate run;
not a general performance claim. RC2 again completed initial
text and images but failed return with HTTP429/no placement.
Pair functional_pairs=0 correctly reflects failed comparator.
Independent evaluation of existing result with new qualify_arm
gives candidate pass=true, control pass=false. Evidence
slot-tail-vision196k/{pairs.json,summary.json,0-candidate/result.json,
0-control/result.json,per-arm journals}.

Extend driver with explicit candidate-only mode and mandatory
frozen expected output hash in that mode, recording independent
per-arm functional verdicts and preserving each completed arm
before running its comparator. Require complete text/media
coverage, exact within-arm and reference token hashes, exact
prompt/output counts, correct media answers and actual overlay
windows, fixed capacity, sampled board floor768 MiB, no fatal
diagnostics, and nonzero actual cache reuse. Do not retry
known-failing RC2 unnecessarily or count that failure as a
successful A/B pair. Nine additional tests; selected suite
132/132 passed. Existing result re-evaluated successfully.

Expand native index test to image-only Host tier: image-backed
but tail-unbacked snapshot removed whole, image slab returned,
aligned snapshot retained. Add targeted no-Host variant of
reduced DFlash2 media-return fixture; keep opt-in since
requires a DFlash2 vision artifact. Run small matrix
RK8V4/RK4V4 x 1 GiB/0 Host cache, each with full token identity
gate. Native tests and two candidate-only exact196K repetitions
started sequentially in job_f6be40c5cbae. No runtime source
changes since 28f49794d. Pending build-slot-tail-regressions.log,
slot-tail-index-expanded.log, slot-tail-native-matrix.log,
slot-tail-<codec>-<scenario>.log, slot-tail-vision196k-repeat/.
Previously proved fix does not imply all alternate codecs or
device-only mode pass yet. Remaining release gates include
matched live coding, concurrency and broader native regression.
No production install, push or release.


## Thirty-sixth handoff: repeatability and cache concurrency matrix

Both independent candidate-only 196K repeats passed every
functional gate with the frozen RC2 cold output hash.
| Run | Cold text s | Return text s | Reused tokens | Minimum board-free MiB |
| --- | ---: | ---: | ---: | ---: |
| Initial fixed build | 81.859 | 6.609 | 188416 | 1692 |
| Repeat 0 | 85.985 | 6.766 | 188416 | 1507 |
| Repeat 1 | 82.141 | 6.921 | 188416 | 1560 |
All 15 candidate requests complete, all nine image answers
correct, six 1024-token output hashes identical to frozen
reference. 96.3351% prompt reuse on all returns, no fatal
diagnostics and reserve above768 MiB. Evidence
slot-tail-vision196k-repeat/{pairs.json,summary.json,per-arm
results and journals}. The full-capacity admission fix is
repeatable for this workload; no general speedup claim.

Reduced 4096-token DFlash2 media-return matrix passed all
four native cases: RK8V4/RK4V4 with 1 GiB Host each reused
3200 tokens; device-only variants reused zero and completed
a full rebuild. All 256 generated IDs per return exactly
matched initial output. Native job_f6be40c5cbae stdout
records exit0 for all four (cmd echo redirection swallowed
the intended per-case exit-code file; individual logs and
job output are authoritative). Expanded index test passed.
No production source changes in this handoff.

Add cache_concurrency_regression.py to run real-artifact
interleaved, lease-park, coalesce, restore-exact-dflash2,
turns-device-only and persist-dflash2 for both rotated
codecs, 12 separate native processes in serial order.
These exercise concurrent prefill, growing lease parking,
coalesced prefix service, exact DFlash2 restore, device-only
turns and persistent cache; not a new concurrent 196K
serving benchmark. Record binary SHA256, source commit,
per-case exit status and explicit native success marker,
wall time, host available and log, persist after every
case. Continue ordinary failed tests, stop on resource
guard or timeout. Six GiB host guard and exclusive test
window. Job_997640befd7e launched, pending
slot-tail-concurrency/{results.json,summary.json,*.log}
and slot-tail-concurrency.log. Broader release and live
coding qualification still open. No install/push/release.


## Thirty-seventh handoff: concurrency results and RK8V4 coalescing diagnostic

Native matrix completed 11/12. Both codecs passed interleaved,
lease-park, restore-exact-dflash2, turns-device-only and
persist-dflash2. RK4V4 coalesce passed; RK8V4 coalesce exit1:
"coalesce 3072: the follower generated different tokens than an
uncached run". Neither shared-prefix accounting nor the 3000
token nonaligned case emitted a failure. The failing fixture
uses C2, concurrent prefill, no speculative backend, 512
prefill chunk, FP16 GDN, 16384 physical KV and 4096 logical
context. Shared 3072 tokens, separate 40-token suffixes,
leader output1 and follower output16. This is not the C1
P4096 production workload. No proof yet that failure is
introduced by 28f49794d or pre-existing. Do not waive strict
token equality or general release gate. Evidence
slot-tail-concurrency/{results.json,summary.json,rk8v4-coalesce.log}.

Add opt-in NINFER_HYBRID_COALESCE_DIAGNOSTIC=1 to the same
native fixture: report fresh follower, same-prompt repeat,
sequential leader/follower, concurrent leader/follower,
reused frontier, generated IDs and content logprobs. Keep
the original test's strict output and reuse gates. Optional
NINFER_HYBRID_COALESCE_EAGER=1 disables CUDA graphs in the
diagnostic fixture. Diagnostics enable raw output and
logprobs, which can change execution routes; they are not an
unmodified reproduction. Extra admission trace records
actual emergency slot-tail reclamation when it occurs.
No change to the eviction decision or production defaults.

Rebuilt native tests and probe 9/9 successful. Four RK8V4
diagnostic cases launched: FP16/FP32 GDN x graph-auto/eager,
experimental routes disabled. Pending complete per-case
logs coalesce-diag-fp16-*-eager-*.log and status file,
job_68de096ce86b. Need compare original unmodified fixture
and exact pre-fix control if causal attribution remains
unclear; no rollback of cache fix, no production changes.
Long live coding screen remains open.

Diagnostic matrix completed: FP16 graph-auto/eager both
exit1, FP32 graph-auto/eager both exit0. All four fresh,
same-prompt repeat and sequential-follower outputs match
16/16 token IDs; cached repeat and sequential follower
reuse2560. Concurrent follower reuses3072 in all four.
FP16 first six IDs match reference; divergence starts
at output7 (26 vs14). First-token logprob already differs
(-6.53903 fresh vs -6.53404 concurrent). FP32 concurrent
matches all16 output IDs, with or without graphs.
All four concurrent 3072-frontier quotes have free208,
need1, restored0, ordinary evictable0, slot_tails0; no
emergency reclamation observed anywhere in those logs.
Thus the new emergency eviction is not exercised by
this reproduction. The differing cached frontier is a
remaining confound: compare sequential restore at an
explicitly forced identical 3072 frontier before
attributing to FP16 snapshot conversion or concurrent
execution. Exact pre-fix binary comparison still not
performed. No change to production FP16 profile, no
equality-gate relaxation. Evidence coalesce-diagnostic-
status.log and coalesce-diag-fp16-*-eager-*.log.


## Thirty-eighth handoff: matched frontier and effective chunk diagnosis

Force a raw end anchor at shared_tokens+1 in the opt-in
coalesce fixture, so the subsequent sequential follower
must reuse exactly3072 tokens rather than the previous
2560 frontier. RK8V4 FP16 graph-auto run reproduced the
concurrent follower's exact 16 IDs and printed logprobs,
diverging from fresh at output7. Thus concurrent execution
is not necessary to reproduce the discrepancy. No emergency
tail reclamation, free208 need1, no Host restore. Evidence
coalesce-aligned-fp16.log; native build7/7.

Restrict existing synchronous cache trace to a selected
frontier with NINFER_CACHE_TRACE_FRONTIER=3072, log observed
chunk boundaries when this option is set. New comparator
collects ordered full GDN/state/KV occurrences, checks
coverage, hashes raw payload and metadata; reports hidden
separately because nonfinal chunks need not refresh it.
Unforced eager trace: two resume3072 occurrences, 97/97
state fields (48 conv +48 recurrent +1 hidden) and 64/64
logical KV fields identical. No fresh chunk3072 occurred.
Evidence coalesce-state-trace/{comparison.json,index.jsonl,
kv.jsonl} and coalesce-state-trace.log, native build10/10.

The fixture asks for512, but startup effective_prefill_chunk
uses causal_softmax_attention_prompt_aligned_chunk unless
NINFER_PREFILL_ALIGN=0. Actual RK8V4 step width640 on this
RTX4090. The strict equality test's original comment assumes
equal chunk boundaries, which is not true for 3072/640.
Using the existing diagnostic split hook
NINFER_DIAGNOSTIC_SPLITS=3072, the trace shows
640,1280,1920,2560,3072,3112. Native coalesce passes;
fresh, same-prompt, sequential, forced-anchor and concurrent
follower all match16/16 IDs and printed logprobs. Across
8 complete frontier occurrences, all28 pairwise comparisons
have zero differences in96 GDN and64 logical KV fields.
Some continuation hidden copies differ; the nonfinal hidden
is not necessarily refreshed and is not the text suffix's
live recurrent input. The forced split changes the fresh
baseline itself (first token198 rather than14), not a
recovery of the original unsplit arithmetic. Evidence
coalesce-split-trace/{comparison.json,index.jsonl,kv.jsonl}
and log; build10/10. Identical matched-partition recurrent
and KV bytes and outputs rule out a snapshot-copy defect
for this fixture, not every possible cache bug.

Independent control with NINFER_PREFILL_ALIGN=0 (requested
512 effective512), no forced split, FP16 graph-auto:
native pass. Fresh, repeat, sequential, anchored and
concurrent follower identical16 IDs; first four printed
logprobs identical, concurrent logprobs differ slightly.
This confirms the intended equal-chunk token gate with
real chunk alignment controlled. Does not establish
bit-identical concurrent arithmetic at arbitrary shapes.
Evidence coalesce-no-align-fp16.log, job_b58a71044d8c.
No runtime alignment default changed. Do not silently
replace the original auto-aligned 11/12 result with a pass,
or disable alignment for production. Next qualification:
explicit matched-partition fixture and separate auto-aligned
coverage, preserve both outcomes. Actual pre-fix binary
comparison remains outstanding. The larger goal of
shape-independent FP16 numerical equivalence remains open.
Two new Python tests, selected suite134/134 passed.
No production source arithmetic edits, install/push/release.


## Thirty-ninth handoff: matched-partition gate and bounded scored replay

The native concurrency regression driver now explicitly selects
auto alignment for its ordinary matrix and removes inherited
diagnostic/trace flags. A separate --matched-partition mode
runs only coalesce on RK8V4/RK4V4 with NINFER_PREFILL_ALIGN=0.
Original strict native fixture, FP16 GDN, diagnostic logprobs
off, no forced split, no numerical gate changes. Both native
cases passed: RK8V4 10.688 s, RK4V4 10.672 s.
Evidence coalesce-matched-partition/{config.json,results.json,
summary.json,per-codec logs}; original auto-aligned 11/12
result remains. These are matched-partition correctness
controls, not speed tests or a fix to arbitrary-shape parity.

R22/B6: add optional duration_seconds to scored_replay and
duration_s to adaptive_replay.run_arm, leaving the existing
fixed-work default unchanged. Repeat the existing read/mixed/
long tasks with stable order and distinct deterministic seeds.
A 900s monotonic task-admission window starts after setup;
finish the final admitted task, count it only if completion
precedes the deadline. Failed tasks stop the timed arm and
remain recorded. Each task remains bounded by existing turn
limits and 120s request socket timeout; parent process hard
limit window+240s, with server/monitor cleanup. The 15-minute
window is not a hard kill of an in-progress request.

timed_build_replay.py compares frozen RC2 against isolated
combined candidate, exact physical/logical196608, fixed8GiB
Host, original production alignment, experimental flags off,
same scored fixture, separate server starts and AB/BA ordering.
Record manifest hashes, frozen launcher/reference hashes,
engine identity, TTFT/gaps, all scored requests with journal
joins, output correctness and 250ms sampled board reserve.
Report completed correct tasks within the window, total
correct/started and exact common request-hash sequences
separately. Do not equate aggregate tokens or equal task
counts with bit-identical work. A repeated warm fixture
exercises tool calls, edits, tests and simulated compaction;
this is a scored HTTP agent replay, not an actual Qwen Code
CLI benchmark or independent diverse cold workload. Different
work counts are legitimate in a timed screen, not proof of
isolated kernel speedup. Host guard before each arm only.
All started tasks must score correct, all requests must join,
both windows must complete, settings must match, no fatal
diagnostics and board reserve >=768MiB. No new promotion gate.

16 new accounting/qualification tests; selected suite150/150
passed, separate scorer+timed suite24/24 (16 overlapping,
8 additional). Native runtime unchanged in this handoff.
Pending fresh server rebuild and first 900s A/B pair, two
further counterordered pairs and actual CLI qualification.
No production launch changes, merge, push or release.


## Fortieth handoff: first 900s pair completed and common-work analysis

Native serving build10/10 successful at c06fea3e5.
Timed agent pair0 completed both windows, frozen RC2 first,
candidate second. Same physical/logical196608, fixed8GiB,
RK8V4, FP16, K7/N24, original prefill alignment; experiments
off. Functional, settings and safety gates all passed.
| Metric | RC2 | Candidate |
| --- | ---: | ---: |
| Correct tasks within900s | 217 | 220 |
| Correct/all started incl overrun | 218/218 | 221/221 |
| Joined completed requests | 1087/1087 | 1102/1102 |
| Elapsed including final task s | 901.522 | 900.427 |
| Minimum sampled board-free MiB | 1482 | 1937 |
| Client TTFT P50 ms | 44.973 | 49.398 |
| Client TTFT P95 ms | 66.591 | 68.315 |
| Output gap P95 ms | 241.294 | 233.412 |
| Queue wait P95 ms | 5.582 | 5.297 |
| Completion tokens (all work) | 168046 | 170364 |

+1.3825% completed tasks/window. One pair, warm repeated
fixtures, no >=5% confirmed improvement. Board minimum is
sampled and board-wide, not a measured reduction in process
allocation. Both servers no fatal diagnostics.

Original exact_common_tasks=0/217 is a strict raw JSON
hash result. Investigate before interpreting it as different
model outputs: src/serve/openai_chat_response.cpp creates
new_openai_chat_tool_call_id() for generated tool calls,
src/serve/openai_common.cpp uses random_device-seeded
mt19937_64 to produce call_ IDs. ArmClient.assistant_message
includes these IDs, and later request history includes the
correlated tool_call_id. Thus even identical tool behavior
can create different raw hashes. Original raw hashes and
verdict remain unchanged. No token identity assertion from
this observation; original payloads were not retained.

New offline analyze_timed_common_work.py compares all
common started tasks (including the completed overrun),
deterministic seeds/stages, exact tool events (arguments
and tool result SHA256), expressions, test scores, usage and
all observed work counters. Refuses incomplete/duplicate
request evidence, reports action/schedule mismatches
separately, and keeps raw hash matches separate.
Pair0: 218/218 common task scores and tools identical,
1087/1087 common requests identical in all14 measured work
fields. Same completion168046, thinking92838, computed
prefill205697, cached31489314, drafted257940, accepted132605,
host restore128707463168 bytes, decode rounds35368.
Raw input hashes290/1087, raw output362/1087.
Common request wall sum900.364825 vs887.842078 s
(-1.39085%); this is matched observable work, not isolated
kernel timing or exact token identity. Same full set of
common requests, no filtering on raw hash matches.
Evidence timed-agent-900s-pair0/{config.json,result.json,
common-work.json,per-arm metrics/journals/scores}.
12 new analysis tests; selected suite170/170 passed,
including original scorer and metric tests. No changes
to running benchmark code or runtime in this handoff.
Counterordered pair1 (candidate then RC2, seed20042) launched
using unchanged driver and binaries, job_ e026a778832a
(remove space in job ID), timeout3000s. Pending
timed-agent-900s-pair1.log and result.json.
Final third pair, Wavecut long replay, actual CLI and full
relevant native suite still open. Production unchanged.


## Forty-first handoff: matched server phase timing and real CLI harness

Pair0 common-work-v2.json adds phase totals for the same
1087 shared requests, no filtering on raw hash agreement.
| Server journal phase | RC2 s | Candidate s | Change |
| --- | ---: | ---: | ---: |
| prepare | 1.552070 | 1.565266 | +0.850% |
| prefill | 91.940015 | 91.616959 | -0.351% |
| decode | 794.924072 | 777.092732 | -2.243% |
| total | 890.042727 | 871.841671 | -2.045% |
| ttft (sum) | 94.592873 | 94.242202 | -0.371% |

TTFT overlaps other phase timings, not an additive component.
First task cycle (16 requests): prefill54.127853/54.906414,
decode14.536101/14.718189, total68.766567/69.719331
(+1.386% slower). Repeated cycles (1071 requests):
prefill37.812162/36.710544, decode780.387972/762.374543,
total821.276161/802.122340 (-2.332%). Thus the observed
advantage is dominated by warm repeated decode work, not
improved cold long-prefill. Both runs still have matching
observable work counters, not proven token identity.
The timing analysis is offline and does not change any
benchmark or runtime configuration.

Prepare bench/agentic_ab/qwen_cli_replay.py from the previous
successful read-only local CLI protocol. Pin supplied CLI entry
SHA256, package.json SHA256/version, Node version, executable
and runtime/kernel manifests. Current installed CLI package
metadata says0.25.3, unlike the previous0.29.1 runs; no update
or assumption of compatibility. Fresh QWEN_HOME, runtime,
project and isolated ordinary home/AppData/temp fallback;
dummy local key, loopback only, no MCP, no shell or edit tools.
Three tasks in a resumed session: exact file expression after
actual read_file call, literal32-entry squares dictionary,
repeat. Parse output AST without executing generated source.
Require successful terminal, correct tool name/path/result
and same session ID, exact arithmetic expression/dictionary,
no tools for generation, no denied permissions, successful
server terminal records, fixed196608 capacity, fixed8GiB host,
startup and sampled board-free>=768MiB, unchanged fixture and
matching engine settings. Tool allowlist and profile isolation
are benchmark configuration, not an OS security sandbox.
Short read-only CLI qualification only; actual CLI edit/test
and compaction coverage remain open. No live CLI run yet;
existing 0.29.1 transcript scorer validated3/3 offline.
22 new CLI scoring/settings tests plus one phase-accounting
test, selected suite193/193 passed. Pair1 remains in progress;
do not launch concurrent GPU jobs, rebuild the serving
artifact, or edit the active timed replay driver. Pair2 and
subsequent real CLI A/B remain to be executed once exclusive
GPU window available. No production changes, push or release.


## Forty-second handoff: profile proposals and timed pair aggregation

Pair1 candidate completed 215 correct tasks within900s,
216/216 including overrun, minimum sampled board free1852MiB.
RC2 comparator remains active. No final paired delta yet.
Do not start pair2 or rebuild the serving binary concurrently.

R22.4 qualification drafts recorded in
rtx4090-qwen-profile-proposals-2026-12-03.md. Balanced: exact
196608 physical/logical, 8GiB Host, C1, current K7/N24/P4096
policy. Low-latency C2 explicitly withheld pending native
auto-aligned arithmetic and concurrent-serving gates.
Long-context: exploratory auto capacity with512MiB graph
allowance and1664MiB headroom, 8GiB Host, same logical196608.
Previous 2/2 mixed vision screen passed under that policy,
but 24GiB coding screen did not meet performance gate;
combined build/8GiB requalification is still needed. Do not
confuse higher physical capacity with extended model context.
No launch scripts installed or changed. Rollback preparation
and authorization requirements documented.

R23.3: summarize_timed_pairs.py validates frozen config and
binary manifests, distinct rep indices, deterministic seeds,
AB/BA order and 900s windows. Recomputes common-work analysis
from stored metrics. Reports partial/pending/failed pairs
without promoting them. Keeps functional safety gate,
observable common-work regression screen and 5% median
throughput target separate. No token identity or release
approval assertion. 15 additional unit tests; selected
suite208/208 passed. Ran against existing pair0 and incomplete
pair1. Evidence timed-agent-progress-summary.json:
functional1/3, matched observable work1/3, missing/pending2,
median task delta+1.3825%, common wall-1.39085%, final gates
false. The third pair has not been started. No GPU work
launched or executable modified during this handoff.


## Forty-third handoff: second timed pair and CLI preflight

Pair1 (candidate first, RC2 second) completed both 900s windows.
Both completed215 correct tasks within900s and216/216 including
overrun. Both 1081/1081 requests joined. Minimum sampled board-free
1685/1852MiB RC2/candidate. Same effective settings, safety passed.
All216 common task scores and tool events match, all1081 requests
match all14 observed work fields. Raw input hashes288/1081,
output360/1081; token identity remains unproven.
| Common work phase | RC2 s | Candidate s | Change |
| --- | ---: | ---: | ---: |
| Request wall | 901.912762 | 905.890952 | +0.441% |
| Prefill | 92.752490 | 94.415830 | +1.793% |
| Decode | 797.295919 | 799.056017 | +0.221% |
| Server total | 893.227320 | 896.610668 | +0.379% |
First task cycle total70.061766/72.120367 (+2.938%);
repeated cycles total823.165554/824.490301 (+0.161%).
The first pair's warm decode improvement did not repeat in BA order.
No robust speedup established. Two-pair median task throughput
+0.69124%, common request wall -0.47488%, both within ordinary
variation. Cold first-cycle total was slower in both pairs, one
above2%; keep separate and investigate if reproduced.
Evidence timed-agent-900s-pair1/common-work-v2.json and
timed-agent-two-pair-summary.json. Updated profile proposal evidence.
Pair2 started using identical frozen serving artifact, launcher,
reference and environment, AB order, seed30042, job_a65f3318eb5d.
Full three-pair verdict pending. No concurrent GPU jobs.

R22 actual CLI preflight: current package 0.25.3's
TOP_LEVEL_HELP_OPTIONS definitions contain all intended CLI flags,
including max-wall-time, max-session-turns, advisor off, read-only
core-tools and session resume. Do not equate static flag inspection
with a successful invocation. Harden qwen_cli_replay.py to record
hashes of bin entry, cli.js, package.json and bundled chunks/*.js,
verify before and after each arm. Not a complete dependency/OS
attestation. Run isolated --help preflight before each server startup.
On CLI timeout request taskkill /PID <owned child> /T /F and clean
the wrapper; never kill unrelated node.exe instances. This is
best-effort process-tree cleanup, unit tested, not a proven sandbox.
Three new unit tests cover bundle mutation, missing help options
and targeted timeout cleanup. Selected suite211/211 passed.
No live CLI run yet; GPU reserved for pair2. Native CTest inventory
440 tests, not executed in this handoff. Full suite and actual
CLI qualification remain open. No runtime binary, production
launcher, model, push or release changes.


## Forty-fourth handoff: broaden Python coverage and prepare full native regression

Pair2 RC2 arm completed215 correct tasks within900s,
216/216 including the overrun; minimum board-free1647MiB.
Candidate arm running. No paired performance result yet.
The frozen serving binaries and timed driver remain unchanged.

Expanded GPU-free top-level Python suite from the selected
211 tests to all40 test_*.py modules except the live
structured-output script, which requires an explicit server
and artifact. 318/318 passed in1.41s, no skips. OMP/MKL
threads limited to1; these short CPU test runs occurred
during the timed comparison, so perfect CPU isolation is not
claimed. After adding seven native qualification tooling
tests, all41 offline top-level modules passed325/325 in1.34s.
Evidence python-top-level.xml and python-top-level-v2.xml.
The separate CI artifact/converter/reference/pods suites
and native live structured-output test remain to be run.
The initial Windows wildcard invocation collected zero
tests because cmd.exe does not expand globs; corrected by
explicit Python pathlib enumeration, no test outcome hidden.

R22.3: CTest inventory shows440 tests, 31 missing standalone
executables in the targeted development build. Existing
ninfer_tests bundle alone cannot qualify all440 tests.
New native_release_regression.py plans35 native targets
(including bundled tests, runtime DLL staging and two
schema probes), builds after the exclusive GPU guard,
re-inventories and verifies commands and test executable
arguments, records executable/DLL hashes, runs CTest serially
with timeout and JUnit report. Explicitly separates passes,
skips, failures and missing/unclassified results; skipped
tests are never counted as passes. Does not globally inject
the Huihui artifact into unrelated model fixtures. Requires
MSVC developer environment and12GiB available host RAM
before build/test; not continuous resource monitoring.
Seven offline tests cover missing standalone/script
dependencies, inventory changes and JUnit accounting.
Native inventory and target planning validated on actual
build directory; full target compilation and live CTest
execution not yet performed. Run after the third timed pair
and the actual CLI comparison, without interfering with GPU.
No production source arithmetic edits, installed profile
changes, push or release.


## Forty-fifth handoff: native JUnit preflight and sequential CLI qualification

Real CTest 4.4.4 preflight used three inert Python subprocesses
with exit0, exit77 (configured skip), and exit1 (intentional
failure). The actual generated JUnit report was parsed
correctly: 1 pass, 1 skip, 1 failure, no missing records;
skip reason SKIP_RETURN_CODE=77 and failure output retained.
Evidence ctest-junit-preflight/CTestTestfile.cmake and report.xml.
This is a test of the qualification tooling, not a result of
the 440 native runtime cases. No compiled code or serving
artifact was changed.

CI Python dependency inventory: torch, numpy, safetensors,
jinja2, gguf, pytest, requests and jsonschema are present;
tokenizers and transformers are absent in Python3.11.
The condense-vocabulary test has an explicit tokenizers
importorskip. Do not silently count missing-dependency skips
as passes. Full CI artifact/convert/reference/pods suites
are still unrun on the combined source; run after timed
GPU qualification, with missing dependencies addressed
or explicitly documented. No package install during timing.

Pair2 candidate had194 correct completed tasks at814.4s
when inspected. Existing pair2 job remains active.
Started finite local controller run-post-timed-cli.py,
job_dab98190ad47: bounded240s handoff wait for final pair
verdict and exclusive window on18189/18589, recompute
all three paired verdicts from raw metrics into
timed-agent-final-summary.json, require all functional
pairs and frozen launcher/candidate/RC2 manifests, then
run the isolated installed0.25.3 Qwen CLI pair0 using
qwen_cli_replay.py. If any functional/hash/resource gate
fails, stop and retain evidence. No concurrent GPU jobs.
Outputs post-timed-cli-controller.log and
combined-qwen-cli-pair0{.log,/config.json,/result.json}.
The controller is a running host test job, not completed
CLI evidence. Full native compile/CTest remains separate
and has not been started. No install, push or release.


### Final timed comparison completed

Pair2 passed: RC2 215 correct tasks within900s, candidate216;
216/216 and217/217 including overrun. Sampled minimum board
reserve1647/1581MiB. All1081 common requests matched observed
work counters, common request wall delta -0.20328%.
First task cycle server total +0.14516%. Unlike the earlier
pairs, candidate board reserve is slightly lower; no general
VRAM improvement claimed.

All three counterordered pairs at fixed196608/8GiB completed
functional and matched observable-work gates, with frozen
binary/configuration manifests. Across the 45min measured
windows per build: RC2 647, candidate651 correct tasks.
Median paired throughput delta +0.46512%; median common
request wall delta -0.20328%. Common request wall deltas
-1.39085%, +0.44108%, -0.20328%; all <=2% regression screen.
Cold first-cycle server total deltas +1.38550%, +2.93827%,
+0.14516%; no repeated >2% regression on this fixture,
but no cold speed advantage. Raw JSON identity not proved;
the work equivalence is based on actual per-request counters,
tool events and task scores. The 5% performance target is
NOT met. Functional stability fix remains independently
justified, not marketed as a throughput optimization.
Evidence timed-agent-final-summary.json (all3 pairs);
no automatic release approval. Local controller has started
actual Qwen Code 0.25.3 RC2 arm; no CLI outcome yet.


## Forty-sixth handoff: real Qwen CLI pair passed, native target correction

Actual installed Qwen Code0.25.3 read-only A/B pair0 completed
3/3 correct tasks per arm, 6/6 server terminal records per arm,
same effective engine settings, no fatal diagnostics. CLI bundle
hashes checked before/after each arm, profile isolation, read tool
and resumed session gates passed. RC2/candidate seconds:
read29.469/28.344, generate17.453/20.016, repeat3.609/3.468,
total50.531/51.828 (+2.5677%). Board minimum1839/1845MiB;
max prompt38271/38214. Work differs: completion4438/4873,
thinking916/1411, computed prefill97609/97833, cache hits56508/56695,
drafted6523/7341, accepted3721/4054, rounds716/818. Semantic
quality passes, exact matched-work performance not established.
Real CLI counterordered repeat, edit/test and long-session
coverage remain open. No claim of a regression or speedup from
this single nonmatched pair. Evidence combined-qwen-cli-pair0
/{config.json,result.json,per-arm scores,streams,journals}.

First native-release-full job aborted before compilation:
CTest hides command for missing executables; the selected-upload
stress test shares ninfer_artifact_materialization_test instead
of owning a standalone target. Correct explicit alias based on
tests/artifact/tests.cmake and generated CTest file. Add target
help inventory validation so unknown targets fail before build.
All34 unique planned targets verified against actual Ninja help;
9/9 native qualification tool tests passed (two additional).
Retain original failed build log and summary; no native test
result from this failed attempt. Retry isolated full native
build/CTest with corrected driver. No product runtime change.


## Forty-seventh handoff: full native build completed and CPU CI environment

Corrected native-release-full-v2 build completed70/70 compile/link
and staging steps with34 verified targets. CTest inventory and
executable argument checks succeeded, serial execution started.
At first inspection180/440 tests had completed; later log reached
196/440, no failures observed in that prefix, normal artifact-
dependent skips retained. Full CTest result is pending, not a pass.
Job_e69adafe0f71; evidence native-release-full-v2/{build.log,
inventory-before.json,inventory-after.json,test-artifact-hashes.json,
ctest.log,ctest.xml,cases.json,summary.json} as files become available.

Create ignored ci-python-venv with system-site-packages to reuse
existing CPU test dependencies; install missing tokenizers0.23.3,
transformers5.25.1 and pip-resolved dependencies into that venv,
not the user's main Python. Dependency install succeeded, log
ci-python-dependencies.log. No package updates in the production
environment. The isolated venv deliberately shares existing
system packages, not a hermetic dependency lock.

Finite local controller job_f40bf78d2727 waits for the current
native summary and free GPU/CPU test window (bounded1800s,
available host RAM>=12GiB, no ctest process); then executes
the full CI artifact/convert/reference/pods and offline
top-level Python suites using the isolated venv. CUDA hidden,
CPU threads2, Hugging Face model downloads offline, installed
package versions captured. No overlapping native inference.
Explicit live structured-output script excluded; separately
requires actual model/server. Results pending
python-ci-full/{config.json,packages.txt,preflight.txt,pytest.log,
pytest.xml,status.json} and post-native-python-ci-controller.log.
The driver is an ignored local evidence script, no production
runtime source or launcher change. Native failures/skips and
real-artifact follow-ups still need assessment before release.


## Forty-eighth handoff: native timeout budget and frozen-artifact rechecks

The live full native run reached277/440 completed test records.
One timeout: ninfer_softmax_attention_test, 300.25s. No numerical
assertion failure observed in that log prefix. Other long attention
tests continued, including quantized-depth (289.56s PASS).
Historical same-named test on this host took365.426/367.605/368.470s
in the October31 audit XMLs; these are older builds, not a matched
current performance baseline. The qualification driver's default
300s timeout was too restrictive. Current test outcome remains a
timeout; do not mark it passed until an actual recheck completes.

Change default CTest timeout to1500s, configurable300..3000s,
preserving explicit per-test CMake TIMEOUT values. Active run still
uses its original settings. New native_release_recheck.py uses
the original inventory-after and artifact SHA256 manifest, validates
unchanged CTest commands/properties and executable/DLL hashes,
checks exclusive test window, and runs an explicit named selection
via --tests-from-file. Separate JUnit evidence; no rebuild, no
replacement of the original report. Reject unknown or duplicate
names, missing or changed artifacts, and selections whose declared
timeout budget cannot fit the bounded host job. Wide attention has
explicit7200s timeout and therefore cannot be scheduled by this
bounded recheck driver; it may need a separate longer local test
strategy if the original run does not finish it. Six new offline
tests and nine existing regression-driver tests passed15/15.
The current full native job continues; do not launch the retry
concurrently with native or queued Python CI. Host job duration
ceiling and CI handoff timeout may require a separate continuation.
No product runtime, launcher, model, push or release changes.


## Forty-ninth handoff: native progress and bounded follow-up controller

Full native job still active. At log snapshot349/440 recorded:
292 passed,56 skipped,1 timeout (softmax_attention_test).
Inkling2 kernels passed204.49s; DFlash2 attention passed93.84s;
quantized-depth attention passed289.56s. No additional failed
or exception record at this snapshot. These are provisional
log counts, not a complete CTest verdict. Original Python CI
handoff job_f40bf78d2727 exhausted its1800s wait before native
completion; it did not run pytest. Retain the failed controller
log. No inference correctness failure is inferred from this
orchestration timeout.

Started bounded local run-native-final-followup.py controller,
job_0c733b833715, after verifying the original controller ended.
Wait up to1200s for native summary and exclusive window;
run isolated CPU CI (600s pytest cap); require complete
native cases.json, confirm softmax failed with Timeout reason,
then invoke frozen-artifact recheck with1500s test default,
1650s CTest wall cap. Controller time limits fit3600s remote
ceiling; if native summary never appears, stop rather than
accept partial evidence. Preserve both original and retry XML,
all artifact hashes and inventory checks. This is running host
work, not completed evidence. No concurrent GPU tests.
The wide attention test has its own7200s CMake timeout;
if the original overall job cannot finish, a separately
bounded continuation may be required. No runtime edits,
product installation changes, push or release.


## Fiftieth handoff: recover interrupted native qualification

Original native-release-full-v2 remote job ended at its one-hour
ceiling. No active CTest process, final summary or JUnit XML.
Console log has399 consecutive terminal records whose indices
and names match the frozen440-test inventory:342 passed,
56 skipped, one timeout (case268 softmax_attention_test).
Wide attention case370 passed307.91s; GDN replay fold wide
passed174.88s. Case400 was started but has no terminal record;
cases400..440 remain unqualified. Do not equate the console
prefix with a completed XML report. Both queued CI controllers
timed out waiting for complete native evidence; neither ran
pytest or the earlier softmax retry.

Extend native_release_recheck.py with explicit
--allow-batch-wall-cap: preserve every per-test timeout, allow
sum of limits to exceed the aggregate wall cap only when opted
in, still reject any single test that cannot fit. Interrupted
batches remain incomplete. New test covers the cap contract.
Selected driver suite16/16 passed (see launch command).
Launch actual42-case continuation job_24c8ed3c5df4, selecting
the sole timeout and all41 missing cases from strict index/name
validation against original inventory. No rebuilding; unchanged
native inventory and artifact hashes verified by recheck driver.
Default timeout1500s, aggregate3000s, host ceiling3300s,
explicit1800s route limits unchanged. CTest is running case268.
Output native-final-continuation.log and
native-final-continuation/{config.json,selection.txt,ctest.log,
ctest.xml,cases.json,summary.json}. Preserve original log and
separate retry results. Full Python CI remains outstanding;
do not start competing GPU workloads. Original full XML cannot
be reconstructed honestly; eventual combined coverage should
explicitly label399 original console records and continuation
JUnit evidence, retaining the original timeout as historical.
No runtime edits, deployment, push or release.


## Fifty-first handoff: softmax recheck passed, combined native evidence

Frozen-artifact continuation has completed the original case268
ninfer_softmax_attention_test successfully in445.19s, using
the full original test command and1500s default timeout.
No numerical tolerance or test scope changed. Earlier300.25s
timeout retained as historical evidence. At the combined
progress snapshot:399 original console records,7 continuation
console records,349 passed,56 skipped,35 missing,0 currently
failed/timeouts. This is405 distinct cases, not final coverage.
Later continuation log reached10/42 completed, all passed.
Post-run artifact hash verification and continuation XML still
pending. The 445s runtime is longer than older audit results;
those are not matched current baselines.

New summarize_native_continuation.py validates strict CTest
console ordinal, inventory index, test name and status; checks
continuation selection and original inventory/artifact-manifest
hashes, preserves each original/retry history. Final verdict
requires complete continuation JUnit matching its console and
summary and successful completion without post-run hash errors.
Original interrupted run remains console-only evidence; no
fabricated full JUnit. The first parser test exposed CTest's
lack of whitespace before ***Skipped/***Timeout; corrected
optional spacing, then all25 selected driver/accounting tests
passed (nine new). Ran actual evidence into
native-coverage-progress.json. No complete coverage claimed.
Repointed the isolated CPU CI handoff to the continuation
summary (original summary never generated); launched finite
job_d94b12102ff1 with1800s wait and600s pytest cap. It requires
an exclusive window and preserves both earlier controller
failures. Results pending. No runtime source, production
installation, push or release changes.


## Fifty-second handoff: native and full Python qualification complete

Frozen native continuation finished42/42 PASS, no skips/failures,
CTest exit0,947.34s CTest /948.5s controller. Post-run artifact
hash verification succeeded. Combined native coverage verified by
summarize_native_continuation.py:440 unique cases,384 passed,56 skipped,
zero unresolved failures/timeouts/missing, one historical timeout.
Coverage complete and functional pass true; release approved false.
Original399 console records plus42 continuation JUnit records (one
repeated case); no original full JUnit. The final evidence is
native-coverage-final.json, with source hashes and individual histories.
Do not claim all440 passed, nor that all model-dependent skips were
qualified.

Full isolated CPU Python CI completed exit0:964 passed,1 skipped
in29.18s. Skip: quantization/test_groupwise_search.py:237 needs CUDA;
CPU-only torch2.15.0+cpu, tokenizers0.23.3, transformers5.25.1.
CUDA intentionally hidden, model downloads offline. Source7feb13c55.
Evidence python-ci-full/{config.json,packages.txt,preflight.txt,
pytest.log,pytest.xml,status.json}. No production package installation.
Live structured output and separate platform/model-specific tests
remain independent.

Verified actual current serving binary/DLL manifests match original
CLI pair0 for RC2 and candidate; installed CLI bundle unchanged.
Started sequential four remaining CLI A/B pairs (reps1..4,
BA/AB/BA/AB), job_c9c15996c0ad, bounded2700s remote job,
600s cap per pair. Require exclusive GPU window and check hashes
before/after every pair; stop at any functional/configuration failure.
Controller run-cli-remaining-pairs.py (ignored evidence script);
cli-remaining-pairs-controller.log and combined-qwen-cli-pair1..4
directories/logs. Same Qwen Code0.25.3, Node, model, launcher, fixed
196608/8GiB. No claim of matched token work from these semantic
tests. Full five-pair result pending. Existing three timed pairs
passed functional gates but not the5% performance target. Real
Huihui targeted regression and final packaging gates remain open.
No runtime edits, deployment, push or release.


## Fifty-third handoff: five real CLI pairs and long-thinking diagnosis

All five short Qwen Code0.25.3 pairs passed, 30/30 scored tasks
and60/60 terminal server requests, fixed effective engine settings,
same frozen binary/CLI manifests. RC2/candidate wall seconds:
50.531/51.828,54.000/53.641,53.063/55.078,56.000/81.954,
58.593/83.016. Paired median+3.79737%; total272.187/325.517s.
This fails the intended short-run practical speed screen; do not
promote as a faster agent-coding build. All answers correct, but
work differs; not a matched-token kernel benchmark.
Minimum board-free control1610MiB/candidate1578MiB.
Two candidate outliers in reps3/4 request4 reached the full16384
thinking budget, with17825/17905 completion tokens. RC2 corresponding
thinking209/806. Candidate rep3 request4: prefill8.666s,
decode34.027s, ngram accepted15437 of16087 drafted, total42.716s;
RC2 prefill8.759s,decode7.062s,total15.832s. Ngram acceptance alone
does not prove a numerical or proposer defect. Reasoning-loop guard
is opt-in and off in these runs; reported loop_detected=false is
not evidence that a loop was absent. Request4 has eight messages,
20000 requested output tokens, and request5 drops to four messages;
consistent with internal context compaction, not yet proved from
raw payload. The isolated fixture deliberately uses autoCompactThreshold
0.1, so do not equate its frequency with the user's production settings.
No original raw request bodies retained; no exact replay of historical
outliers possible. Do not silently lower thinking budgets or change
production profile.

Add opt-in cli_request_capture.py and --capture-port to isolated CLI
benchmark. Loopback-only synthetic request relay, exact JSON body
bytes and SHA256, draft-session correlation, no authorization header
capture/forwarding, incremental SSE relay, allowlisted paths,
16MiB request bound. Not a production proxy or OS sandbox.
New local transport tests verify body/header/stream preservation and
rejected paths; selected suite36/36 passed. Capture request count must
match terminal server records for a qualified arm. New diagnostic
capture pair job_66a904fe97eb uses existing launcher, frozen binaries,
backend18589/proxy18590, same synthetic fixture, no runtime arithmetic
changes. Output cli-capture-pair0{.log,/config.json,/per-arm
captured-requests}. Proxy overhead makes timing a separate diagnostic.
Exact same-body replay and opt-in conclude guard experiment still
pending; guard not enabled in production. No push/release.


## Fifty-fourth handoff: return to original R03/R13/R14/R15 roadmap

User explicitly prefers normal unrestricted Qwen thinking behavior;
retain xhigh/16384 and no reasoning-loop policy change. The optional
synthetic request capture pair completed functional pass (6/6 scored
tasks, both arms), no further reasoning-shortening experiment planned.
Historical five-pair CLI timing result remains documented; do not
erase the observed wall-time variability or claim a speed win.

R03.3/R15: launched final native shared-prefill matrix against the
fully built test bundle, both rotated codecs, graph-auto/eager,
default arithmetic vs all diagnostic split flags, eight width cases
per arm. Evidence shared-prefill-final-matrix, job_b70ca93cad66.
First three arms completed with native nonzero status, readout counts
2/8,7/8,7/8 respectively. These are known strict numerical gates,
not a new functional pass; no production shared-prefill activation.
Continue investigation only from complete result, not a partial
readout. This is separate from the passing general native CTest suite.

R13/R14: prepare missing fixed8GiB host-cache automatic-KV text/coding
comparison on frozen combined candidate: default graph960/headroom1024
versus allowance512/headroom1664. Extend graph_budget_replay.py to
require cache+4GiB available system RAM for every arm, check fixed-cache
2GiB / auto-cache4GiB host floor at startup and after long branches and
coding, persist checkpoints, record frozen binary/DLL hashes, verify
before/after arms, retain errors and report control as well as candidate
board floor. Existing candidate release-screen criterion retained;
both-arm headroom separately reported. 28 selected offline tests pass,
including explicit fixed8GiB threshold boundary test. These are
checkpoint guards, not continuous host-memory enforcement.

Finite sequential host controller job_7a6f9b126f2d waits for complete
shared-prefill matrix and exclusive GPU window (up to1000s), verifies
frozen native artifact manifest and serving binary/launcher, executes
R03.4 explicit Huihui DFlash2+vision loading test (150s cap), then
two counterordered R13/R14 automatic-capacity text/coding pairs
(1900s cap) with candidate binary and isolated copy of launcher.
No rebuild, no experimental arithmetic activation, no production
configuration change. Evidence huihui-final-loading and
graph-budget-final-8g plus post-shared-prefill-controller.log.
If matrix incomplete/loading fails/resources insufficient, stop.
Numerical shared-prefill failures are retained and cannot promote C2.
Graph budget screen compares a joint graph/headroom policy, not an
isolated graph allowance speed attribution. Actual results pending.
No push, release, or change to thinking limits.


## Fifty-fifth handoff: final shared-prefill results and committed adaptive feedback

Final shared-prefill matrix completed8/8 arms,42/64 readout
cases within tolerance,24/24 eligible full diagnostic split
cases exactly zero logprob delta. Native strict pass0/8;
same known gate pattern as earlier matrix. All default/
diagnostic routes remain unchanged and experimental shared
prefill stays off. Evidence shared-prefill-final-matrix.
Explicit final Huihui loading with DFlash2 and vision PASS:
1229 selected parents,14277813248 resident device bytes,
public vocab248077; selected parent byte sampling and native
inputs validated. Evidence huihui-final-loading/loading.log.
Frozen combined-build automatic graph/headroom policy screen
graph-budget-final-8g has started pair0 control near-limit A
under existing job_7a6f9b126f2d. Do not rebuild its binaries.

R09.4/5: implement a narrow committed-survival feedback change
for Qwen3.5 masked adaptive drafters (DFlash/DFlash2/DSpine).
Previously decode_dflash_batch updated request and pooled
MaskedWidthSignal before the pending transaction had committed.
Stage MaskedRoundFeedback in PendingCandidate instead, only
for full-width neural (not ngram/copy) rounds with licensed
finite metadata. Snapshot pending feedback before resolution,
then publish only after successful full transaction resolution
and stop-hold handling. Reject terminal, cancelled, partial,
stop-held, invalid-width and invalid-count samples. Valid
reject-all with one bonus token remains observed. No acceptance
rule, token verification, fixed K7/N24 configuration or thinking
budget changes. The measured physical execution-cost signal
and precommit width-choice hysteresis are intentionally not
changed by this narrow patch; do not claim all controller
state is transactional. Ordinary fixed-width execution stages
an empty observation. Performance overhead not measured yet.

Added committed_masked_feedback() to existing native CPU
controller tests: nine censored/invalid cases preserve request
and pooled estimate, full accepted and reject-all observations
match one independent update each. Standalone MSVC C++20/O2
compile and test PASS (adaptive-commit-feedback.exe/.obj in
ignored evidence). This tests the controller contract, not
full runtime transaction wiring. Full runtime compilation,
cancel/stop integration and real fixed/adaptive DFlash2
regression remain pending. Current frozen serving binaries and
native build predate this change; their previous successful
qualification must not be attributed to the new source.
Do not start a build over frozen artifacts while the auto-KV
benchmark is active. No production config, thinking policy,
deployment, push or release changes.


## Fifty-sixth handoff: final 8GiB auto-KV results and adaptive runtime build

R13/R14 fixed8GiB auto-capacity screen graph-budget-final-8g
finished2/2 functional pairs,1/2 performance-screen passes.
Same frozen combined serving binary, logical196608, RK8V4,
FP16 GDN, fixed DFlash2 K7/N24, unchanged thinking.
Default960/1024 physical227008 vs512/1664 physical219328
(-7680 tokens/-3.38%); board minima757/988 and818/1132MiB.
Candidate reserve improves231/314MiB, candidate both >=768,
control one below. Available host checkpoints all >19GiB.
All6 paired near-limit output digests match. Coding counters
identical across arms: completion4321, thinking3077, computed
prefill259504, prefix hits531558, drafted6865, accepted3410,
host restore120399872, rounds910. Near-limit A-return restores
2725750784 vs2926290944 bytes (extra191.25MiB candidate);
both cached195583. Not equal near-limit work.
Coding114.2408->104.1222s (-8.8573%),103.1270->104.9632s
(+1.7805%), paired median-3.5384%. Near-limit wall changes
pair0 -0.4869/-6.9531/-6.5900%, pair1 +0.8601/+0.2321/+7.3379%.
Higher reserve supported; no repeated speed improvement claim.
Update profile proposals, retain balanced explicit196608/8GiB
as leading draft; automatic512/1664 remains exploratory.
New combined-build automatic mixed vision still pending.

R09: archived complete prior portable serving tree and32
native manifest files under pre-adaptive-commit-frozen; verified
original test hashes and serving EXE/runtime/kernel hashes
before and after copy. This preserves the previously qualified
artifacts, not a fully independent CTest build directory.
Built committed-feedback source783159b3f in existing SM89
Release tree after GPU became free. All38/38 compile/link/staging
steps succeeded. Native ninfer_qwen3_5_mtp_adaptive_test CTest
1/1 pass0.10s, JUnit available. Evidence adaptive-commit-build.
New runtime SHA256 ae4ab428c50d668e4149ce61a991e56650448677d3068a091fc995f1ff3302e9;
new serve0d9748fc7b459d4234c1459c9d8ce478007f85328bb45b8e931811a837e261f0.
Kernel DLL unchanged. Previous384 native/964 Python pass
counts apply to previous source; only controller test rerun
against new runtime build at this handoff.

Started finite local adaptive-commit-ab job_c4f3a031c7e6:
one old/new pair fixed policy, one reverse-order old/new pair
adaptive policy, same scored tasks/seed42019, explicit196608,
host8GiB, unchanged launcher reasoning, diagnostics sanitized.
Each arm validates effective engine, joins all requests,
checks binary manifests and sampled board floor768MiB.
Separate functional verdict and observed-work equality. It is
a semantic regression screen, not proof of speedup or targeted
cancel/rollback integration. Currently running fixed-old.
No production configuration, push or release changes.


## Fifty-seventh handoff: matched old/new adaptive feedback and real cancellation

Committed-feedback build completed both old/new scored comparisons.
Fixed policy old74.5788846s/new73.0021179s (-2.1142%);
adaptive old97.7027052s/new96.9795216s (-0.7402%).
All12 tasks and62 terminal requests passed; within each policy,
all eight observed aggregate work counters and request counts
match. Fixed16 requests per arm, adaptive15. Minimum board
reserve fixed1797/1768MiB, adaptive1668/1829MiB old/new.
No fatal diagnostics. Evidence adaptive-commit-ab/results.json.
Single matched-observable-work pair per policy, not repeatable
speed or token identity proof. Fixed remains leading profile;
adaptive work differs from fixed. No thinking policy change.

Add explicit adaptive-cancel-stop real hybrid scenario (excluded
from default all). DFlash2 K7 adaptive, N0 to isolate neural
survival feedback, raw deterministic Python repetition fixture,
128-token no-reuse reference. Require actual adaptive rounds,
stop-token partial commit (bounded16 distinct token attempts),
streaming cancellation after48 tokens, zero running/terminal
pending requests after stop/cancel, exact128-token fresh
recovery. Strict recovery may expose width-dependent arithmetic;
do not silently accept a divergence as correct or infer a leak
without diagnosis. This integration fixture exercises behavior,
not direct inspection of private pooled feedback. Native test
bundle build5/5 succeeded; runtime serving binaries not rebuilt.
Started RK8V4/FP16 auto-aligned real test job_207aef3b483a,
360s cap; log adaptive-cancel-stop-rk8v4.log. Result pending.
Follow with RK4V4 and graph/eager as needed, preserve test
binary hash and logs. Existing controller CPU unit checks
cover exact accepted/rejected feedback updates. No promotion
of adaptive mode, product installation change, push or release.


## Fifty-eighth handoff: adaptive stop/cancel results and repeat-only control

Initial RK8V4 adaptive-cancel-stop real fixture exited0 (job_207aef3b483a,
5.93s). Partial stop committed5 output tokens from9 licensed,
one adaptive round; cancellation after57 output tokens and7
adaptive rounds; subsequent128-token fresh recovery exactly matched.
Both stop/cancel released all running and terminal-pending requests.
Same test on RK4V4 exited1: partial stop5/9 and cancellation57/7,
resources released, but strict fresh output equality failed.
Preserve original logs adaptive-cancel-stop-rk{8,4}v4.log.

Added opt-in repeat-only control and width histogram/common-prefix
diagnostics, no relaxation of the strict gate. Rebuilt test bundle
successfully (adaptive-cancel-stop-diag-build.log).
Diagnostic test SHA256
893c3ba485f95ecca904a2717cb9f41fe059dc988381dce01b56f0fe140bc2aa.
RK4V4 repeat-only (no intervening stop/cancel) and stop/cancel
recovery both diverged after84 common tokens; reference width
histogram K3=4,K7=14, both subsequent results K3=1,K7=25.
This localizes the strict identity failure to a condition that
does not require cancellation; adaptive width/round arithmetic
is a plausible explanation, not a proven causal isolation.
RK8V4 repeat-only and stop/cancel both passed128/128 exact,
reference K3=4,K7=14, subsequent K3=0,K7=16.
Preserve strict RK4V4 failure. Adaptive policy stays opt-in;
fixed K7/N24 remains recommended. Neither test directly reads
the pooled survival signal or proves all failure rollback paths.
No new runtime modifications in this diagnostic turn.

Started mixed text/vision automatic-capacity screen using the
new committed-feedback serving binary, verified against
adaptive-commit-build/summary.json. job_500330c2c77b,
two counterordered pairs default960/1024 versus512/1664,
host8GiB, logical196608, fixed K7/N24, thinking unchanged,
no concurrent GPU workload. Evidence graph-budget-final-auto-vision,
manifest/status JSON and final-auto-vision-controller.log.
Separate from prior text/coding screen on earlier binary.
No release approval, push or production change.


## Fifty-ninth handoff: automatic vision reserve rejected, live protocol checks passed

R13/R14 graph-budget-final-auto-vision finished with both pairs
functionally matching text and vision; all four arms pass their
per-arm correctness checks. 8 long text outputs share the frozen
1024-token SHA256;12 correct RED/GREEN/BLUE responses at
512x512,1920x1080,3840x2160; all four returns reuse195583 tokens.
No fatal diagnostics, graph observations within allowances.
Default960/1024 physical227008 vs512/1664 physical219328.
Board minimum control/candidate215/462MiB and1031/356MiB;
candidate both below768MiB. Release-screen0/2, exit1;
manifest post-verification succeeded. Cold wall89.5/97.437s,
83.797/92.281s; return2.813/2.5s,2.344/2.343s.
Reject automatic candidate as mixed-vision standard despite
correctness and earlier text-only reserve results. Board-wide
samples include desktop use; no isolated cause for variability.
Profile proposals updated. Explicit196608 remains leading.

R16 existing live structured-output conformance script passed
both DFlash2 graph and eager modes on new runtime783159b3f.
24 recorded JSON/schema checks (12 each), additional stream,
length, native tool -> constrained JSON, Responses and Anthropic
assertions passed. Each journal19 starts,18 request_done,
one expected client disconnect request_error,3 expected invalid
request rejections; no unexpected failure in test verdict.
Evidence structured-final-live.log and structured-final-live/
live-results.json, per-mode journal/server logs. This is the
existing fixture, C1, explicit4096, BF16 KV, FP32 GDN, legacy
cache256MiB and K7/N15, not the production RK8V4/FP16/196K
profile. Its explicit test-specific reasoning settings do not
alter the production thinking budget. Full 196K structured
conformance remains separately untested.

Started two candidate-only explicit196608 mixed-vision repeats
on new runtime with frozen expected output digest
939ed8966d268ee0f7f37afdde8b08fac1b38c97b525a93d12755e9d48827c7b,
job_7ddde224853e,900s cap. Evidence adaptive-commit-fixed196k-vision.
Same8GiB host,K7/N24,RK8V4,FP16,768MiB board floor; prior RC2
known failing full-capacity control not rerun. No claim of
comparative speed. New runtime still requires final release
qualification, no push/deployment/config changes.


## Sixtieth handoff: explicit196K vision and actual-profile protocol regression

Committed-feedback runtime fixed-capacity mixed vision repeat
completed2/2 candidate-only passes, no comparator speed claim.
Both arms returned the frozen1024-token output hash before and
after three images, all six images correct, five requests each.
Cold86.188/90.203s; return6.641/7.187s, reused188416 of195584
(96.3351%). Minimum sampled board-free1523/890MiB, both above
768MiB floor. Evidence adaptive-commit-fixed196k-vision.
Prefer explicit196608 physical/logical8GiB host over unqualified
automatic-capacity vision policy. No installation change.

Extend existing live structured-output fixture with optional
--profile-launcher; reuse frozen launcher arguments without
changing source launcher. Explicit capacity196608/host8GiB,
C1, RK8V4, FP16, K7/N24/min12, P4096, hybrid cache, vision
and structured output required. Preserve xhigh/16384 server
defaults; original request-level test reasoning settings
unchanged. Validate effective startup identity and binary
manifest before/after each mode. New SSE completion assertion
requires exactly one [DONE] and no later data event.
25 selected offline tests pass,16 new profile checks.
Actual-profile live suite passed graph and eager modes;
24 recorded schema checks (12 each), tool-to-JSON, length,
stream, disconnect/recovery, invalid request, Responses and
Anthropic assertions all pass. Each mode19 starts,18 done,
one expected transport disconnect,3 journaled rejections.
Evidence structured-profile196k-live and per-mode profile JSON.
Maximum actual prompt582 tokens; this verifies full allocation
and configuration with short protocol fixtures, not a
near-limit structured prompt or mixed-concurrency workload.
No continuous board telemetry for this protocol fixture.

R19 targeted native rerun on rebuilt test bundle8/8 pass:
structured output, prefix cache index, request log, Qwen3.5,
Flint, DeepSeek and Inkling frontends, MTP adaptive controller.
CTest JUnit adaptive-commit-targeted-native.xml. Full earlier
440-case native qualification predates committed-feedback
runtime; do not relabel it as a new complete pass.
Started complete isolated CPU Python rerun job_e07909e5cd26,
same CI venv, artifact/convert/reference/pods and offline
top-level tests, CUDA disabled and offline downloads.
Evidence adaptive-commit-python-ci.log/.xml. No new runtime
arithmetic in this turn, no thinking policy, push or release.


## Sixty-first handoff: bounded native requalification, user-directed long-session scope

User explicitly waived additional long agent-coding sessions.
Do not start more lengthy CLI or timed agent replays; retain
existing five short CLI pairs and three 15-minute replay pairs
as historical evidence on the preceding serving build. This
is a scope decision, not a pass of unexecuted new-runtime
performance gates. No thinking policy or budget change.
Full CPU Python rerun finished983 passed,1 CUDA-dependent skip,
zero failures (31.70s), adaptive-commit-python-ci.log/.xml.

R19/R22.3: previous native total measured4213.57s exceeded the
single remote job ceiling. Added --prepare-only to native
release driver and native_release_batches.py: freeze newly
compiled test executable/DLL hashes and inventory; plan
serial non-overlapping CTest batches using historical durations
as estimates only. Preserve CMake explicit TIMEOUT values,
default1500s, separate wall cap3000s per batch and targeted
process tree cleanup. Independent JUnit reports, provenance
checks, reject duplicate/missing results and newly skipped
cases. No reconstruction of missing XML. 29 selected offline
driver tests passed, including4 new batch tests. Planned five
batches covering440 cases:267/10/67/40/56, estimated
828/955/998.8/864.3/773.2 seconds. Estimates not guaranteed.
Started native preparation and batch0 job_826978e1bbf2,
evidence adaptive-native-prepared and adaptive-native-batches.
Subsequent batches must run separately after exclusive GPU
window is available. Full new-runtime native verdict pending.
No production installation, push, or release.


## Sixty-second handoff: native batch path fix

Preparation completed26/26 build/link/staging steps, exit0,
440-case inventory and fresh executable/DLL hashes saved under
adaptive-native-prepared. Original batch0 attempt exited8 before
running any tests: CTest resolves --tests-from-file relative to
--test-dir, but the new batch driver passed a repository-relative
selection path. No JUnit existed. Preserve its directory as
batch-0-path-preflight-failed and original adaptive-native-batch0.log.
No numerical or runtime regression inferred.

Resolve output, build, selection and JUnit paths before CTest;
persist error in batch summary for failed/missing/malformed result
reports. Added a regression test for absolute command paths
from a relative caller directory. Selected batch and native
driver/accounting tests30/30 PASS. Retry job_62627a16088b runs
batch0 against the same prepared artifact manifest, using
adaptive-native-batch0-v2.log and adaptive-native-batches/batch-0.
Actual CTest started and first2/267 passed at first observation.
Remaining four batches still pending. No new runtime source
changes, no rebuild of frozen serving binaries, no additional
long agent tests. Local C:/ninfer-all/models inventory includes
the usable Huihui artifact and a zero-byte Inkling Rank1
experimental placeholder; the latter cannot qualify real-model
compatibility. Other model locations not exhaustively searched.
Do not download or reconvert a model merely to fill a skip.


## Sixty-third handoff: first native batch and package provenance

Native batch0 v2 completed267/267,214 pass/53 historical skips,
zero failures/new skips, exit0, complete JUnit and frozen hash
verification. Aggregate267/440. Started batch1 (10 attention
tests) job_d322fbad9b56, cap3300s remote/3000s batch.
No additional long agent-coding sessions.

R17.4: confirmed flat open-addressed BPE merge table already
present in current src/models/qwen3_5/frontend/tokenizer.h;
sergiuszm b158afe29 is in history. Do not duplicate the port.

R19.4/R22.3: Windows packager previously read current Git HEAD
for BUILD-INFO while a test-only build could restamp the generated
header and leave old portable launchers intact. Observed real
server --version 2026-11-27.2+rtx4090-v0.1.9-72-g783159b3f;
test header rtx4090-qwen-roadmap+rtx4090-v0.1.9-77-g2a5fe6772;
current HEAD11599e1a7. Add windows-release-identity.ps1,
invoked before package output replacement: resolve stamped
Git identity to exact source revision, reject unknown/stale or
dirty-as-clean identity, compare all six actual launcher version
strings with stamped version/build ID under clean PATH. Preserve
existing backend identity/help, PE, device image and archive checks.
BUILD-INFO includes build_id. Non-Git custom restamps no longer
qualify for source-labeled Windows packages. Dirty packages still
cannot prove exact uncommitted source identity. Selected release
tests10/10 pass, including revision/describe, stale version,
preflight order, DLL closure and universal assembly. Real
build-tree guard correctly rejects both stale revision and stale
launcher, release-identity-preflight.log. No package written.
Full six-command rebuild and extracted package verification pending.

Added current major-package status index
rtx4090-upstream-roadmap-status-2026-12-03.md. This is not a
claim that all subitems are finished. No runtime source edits,
frozen native artifacts unchanged, no push/deployment/release.


## Sixty-fourth handoff: attention regression and SM89 extraction verifier

Native batch1 completed10/10 PASS, no skips/failures, CTest
954.87s, previously time-limited softmax_attention_test passed
448.15s under1500s default. Quantized depth286.77s; NVFP4,
K8V4, RK4V4-E8, RK2V4-E8, tensor-share, position split,
invariant and history-rescale tests passed. Complete JUnit and
frozen hashes verified. Aggregate277/440 recorded,224 pass,
53 historical skips,0 failures/new skips,2/5 batches complete.
Started batch2 job_986086e665c4,67 cases, bounded3000s batch
and3300s remote cap. No concurrent GPU jobs.

R19/R22: extend existing universal package extract/validate
helpers with optional architecture list, preserving original
default variants. Check outer volume set exhaustively,
reject empty/oversize parts and noncanonical checksum paths.
Add verify_sm89_package.py for trusted local Windows13.4 SM89
archives: actual 7-Zip extraction to a new directory, metadata,
required backend DLLs and licenses, inner manifest coverage,
actual launcher --version and --help with clean PATH. Report
archive integrity separately from GPU inference and release
approval. New tests include real 7-Zip fixture extraction,
unlisted volume rejection, bad architecture, missing kernel DLL
and noncanonical checksum path. 13 selected release tests
passed, no skips. 7-Zip installed in Program Files, absent
from default PATH; use scoped PATH only. The test archives
contain synthetic files, not actual inference binaries; full
six-command package and extracted real-model smoke still
pending. Current runtime remains frozen. No production config,
long agent tests, push or release.


## Sixty-fifth handoff: remaining native batches and local archive pipeline

Native batch2 completed67/67,65 pass/2 historical skips,
zero failures/new skips, exit0, CTest951.65s. The skipped tests
are NVFP4 INT8 real and NVFP4 TMA staging race, unchanged
from the baseline. Aggregate344/440,289 pass/55 skip,
3/5 complete. Started batch3 job_ebed08da52df (40 tests).
Finite final-batch controller job_2d78100ebb66 waits for
successful batch3 and aggregate384/440, exclusive window and
12GiB host reserve, verifies frozen artifacts, then runs the
last56 cases. No simultaneous GPU tests.

Prepared ignored run-final-portable-package.py for local
qualification only. Require complete440-case native result,
no new skips/failures, unchanged committed revision and compiled
source relative to native preparation. Current diff over compiled
roots from2a5fe6772 is empty. Preserve verified native binaries
and DLL manifest (about1.86GB) before restamping. All six
portable targets exist; dry-run shows20 incremental build steps.
Use existing CUDA13.4.92 SM89 shared runtime, scoped7-Zip PATH,
local version rtx4090-qwen-roadmap. Build all six commands,
check unchanged kernel DLL, package, extract and verify archive
and server hashes. Native evidence predates restamp; real GPU
smoke of extracted package remains required. No publication,
tag or production switch. No additional long agent-coding tests.
