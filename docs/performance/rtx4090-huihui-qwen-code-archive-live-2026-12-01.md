# RTX 4090 Huihui: real Qwen Code session archive pilot

2026-12-01; released NInfer v0.1.8, Qwen Code 0.25.3, native Windows RTX 4090. Follow-up to [source-absent regeneration](rtx4090-huihui-ngram-archive-2026-12-01.md). [Validated machine-readable evidence](rtx4090-huihui-qwen-code-archive-live-2026-12-01.json).

## Method

The actual production launcher was read via -CheckOnly, not modified. Both completed arms used the same executable, model, launcher hash and CLI entry hash: Huihui Qwen3.8 27B GSQ-RCO IQ3S Vision DFlash2, RK8V4, logical 196608, C1, K7, N24/min-match12, P4096, 24 GiB host cache, FP16 GDN, hybrid prefix cache, Vision overlay, xhigh and 16384 thinking cap. Each arm ran a fresh server on isolated loopback port 18589, separate QWEN_HOME and QWEN_RUNTIME_DIR, synthetic 600-function arithmetic source, no production MCPs, read-only plan approval mode, no generated code execution. Test settings used temperature zero and deliberately lowered the client autoCompactThreshold to 0.1 to exercise compaction without a very long replay. The actual CLI sent its normal streaming OpenAI-compatible requests with a dynamic X-NInfer-Draft-Session header. Three separate CLI invocations shared the same session through --session-id then --resume. Both arms used identical client settings; only the 512 MiB archive / 128 MiB per-session server flags differed. Session identities and working-directory names necessarily differ. No user session logs used.

The three tasks were: read the fixture via read_file and identify the expression in record_0017; generate a 32-entry literal squares dictionary; regenerate the dictionary. AST/literal evaluation validated both dictionary outputs without executing them. Each arm had six request_done records with normal stop, exactly one tool call (read_file), zero request errors, three successful terminal CLI results, no permission denials, two explicit chat_compression session records, and unchanged fixture contents. All three final text hashes match between arms. The archive-enabled server bound and published all six requests, with generations 1 through 6; the control bound none. Archive accepted 28 tokens on request 3 and 221 on request 4. No archive proposals were accepted on the final two code-generation turns. The archive functions across resumed CLI invocations and compaction but the live workload does not show the source-absent microbench speedup.

## Results

| Metric | No archive | Archive |
| --- | ---: | ---: |
| Sum of three CLI invocation wall times, s | 45.9580 | 47.6806 |
| Sum of server request durations, s | 42.0194 | 43.8283 |
| Completed streamed requests | 6 | 6 |
| Correct final task results | 3 | 3 |
| Client compression records | 2 | 2 |
| Maximum prompt tokens | 32271 | 32338 |
| Total prompt tokens | 118961 | 119069 |
| Total cache-hit tokens | 27499 | 27500 |
| Total output tokens | 4750 | 5023 |
| Accepted archive tokens | 0 | 249 |

Archive arm wall +3.75%; output tokens +5.75%. One matched feasibility pair, not a statistically qualified performance comparison. Changed reasoning and summary lengths confound wall time; identical final task answers do not imply identical intermediate token sequences. No full 196K workload, cancellation, arbitrary edit workflow, or repeated multi-seed performance qualification in this pilot.

Two attempts were excluded rather than selectively compared: initial archive arm failed before inference because the installed full CLI parser did not accept --workflow-mode despite the fast-path help; initial control arm completed five requests but hit the remote execution tool's 60-second timeout before the final repeat. The completed control reran in a clean directory with a 180-second ceiling. Neither exclusion was a demonstrated NInfer runtime failure.

Raw isolated scripts, stdout, session JSONL and server journals remain local under C:/coding/ninfer-codex-deps/roadmap-qwen-live-archive-v2 and -v3. Production Qwen settings, NInfer startup script, release and binary were not altered. Keep archive opt-in: this is integration correctness evidence, not justification for a default change. Next steps: longer representative single-agent read/edit/compaction replays with multiple repetitions, matched task scoring and archive hit breakdown, plus cancellation/stream recovery; reject general speedup claims unless repeated evidence supports them.
