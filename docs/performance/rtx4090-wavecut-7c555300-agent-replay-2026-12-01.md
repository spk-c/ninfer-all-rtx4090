# RTX 4090 Huihui: matched WaveCut 7c555300 sync agent replay

## Builds and integration

Compared the published WaveCut Windows CUDA 13.4 multi-architecture package 2026-12-01.4 (7c5553000779eec3f0a3f79f3cb7c6a1b9b98453) with a native SM89 fork build at a212546cba80557d0c3ed4d2da01931b546312f6. The fork RC1 source 12f84fdbe was merged with exactly the published reference's upstream commit, rather than a newer moving master. The conflict-free merge was 54b082942. Compilation exposed one stale Inkling2 Rank-1 quantization call; a212546cb updates it to the upstream MoeMatrixActivation plan while retaining the BF16 middle. Normal incremental CMake/Ninja build succeeded after the correction. A local edit backup was moved out of the product source roots and the build identity regenerated cleanly. No PR #75 changes, production launcher changes, release replacement or Stable update.

## Method

The same existing Huihui Qwen3.8 27B GSQ-RCO IQ3S Vision DFlash2 artifact and actual launcher arguments were used (196608 logical context, RK8V4, C1, K7/N24, P4096, FP16 GDN, 24576 MiB host cache, xhigh, 16384 thinking cap). Fresh isolated Qwen Code 0.25.3 profiles, temperature zero, read-only plan mode, synthetic 600-function arithmetic fixture, one tool read and two deliberately triggered compactions per session (test-only autoCompactThreshold 0.1). Three separate resumed CLI tasks: read the expression, produce the 32-entry squares dictionary, regenerate it. AST/literal evaluation scores the code without executing it. No user chat logs. Identical normalized launcher arguments, launcher/CLI/fixture hashes and client settings verified across all ten sessions. Only binary, journal path, per-run session IDs and working directories differ. Archive disabled in every arm. Wall excludes server startup but includes three CLI process invocations.

New paired order: sync/WaveCut, then WaveCut/sync. Four complete new sessions, 24 streamed requests, 12 scored final tasks, eight compaction events. All final answer hashes agree across the fresh runs. No errors or permission denials, one read_file call per session and unchanged fixture. Historical six sessions are separately retained in the JSON; they are not pooled with the fresh pairs for the direct comparison.

| Fresh pair | WaveCut CLI wall s | Synced fork CLI wall s | Fork wall change |
| --- | ---: | ---: | ---: |
| 0 | 48.515 | 46.032 | -5.12% |
| 1 | 45.930 | 47.665 | +3.78% |
| Mean / two-sample median | 47.222 | 46.848 | -0.79% |

| Metric (median over two sessions unless count) | WaveCut | Synced fork |
| --- | ---: | ---: |
| Server request wall s (sum per session) | 43.288 | 42.834 |
| Prefill t/s (computed tokens / prefill seconds) | 3616.50 | 3614.22 |
| Decode t/s ((output tokens - first token per request) / decode seconds) | 268.46 | 279.08 |
| Output tokens | 4736 | 4795.5 |
| Max prompt | 32661 | 32655 |
| Correct final tasks | 6/6 | 6/6 |
| Successful streamed requests | 12/12 | 12/12 |

The new fork shows +3.95% median decode rate but only 0.79% lower mean CLI wall. Opposite paired outcomes and different intermediate reasoning lengths make this practically a tie. The prior RC1 historical median was 47.827 s, 7/9 correct tasks (one incorrect square propagated to the repeat); historical WaveCut was 45.852 s, 9/9. The fresh sync did not reproduce that error, but two sessions on a small synthetic task cannot prove a quality fix. This is not a matched comparison against the previous RC1, a long 128–196K agent workload or a general throughput/quality qualification. The official reference is multi-architecture; the fork is SM89 only, so no attribution of small differences to one patch or compiler flag.

Machine-readable reduced results and binary/fixture hashes: [JSON](rtx4090-wavecut-7c555300-agent-replay-2026-12-01.json). Local raw scripts and logs in C:/coding/ninfer-codex-deps/wavecut-vs-sync-agent and wavecut-vs-rc1-agent.

## Disposition

Keep PR #74 draft and the published RC1/Stable v0.1.8 unchanged. The new build is suitable for additional isolated tests. The Inkling Rank-1 API adaptation has compiled but its real-artifact path has not been rerun in this round; full release regression and longer scored coding workflows remain outstanding. No claim that the fork is faster generally.
