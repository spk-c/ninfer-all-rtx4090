# RTX 4090 Huihui: current-profile draft width and agent replay

2026-12-01; installed NInfer v0.1.8 on native Windows/WDDM, RTX 4090. [Validated JSON](rtx4090-huihui-draft-width-2026-12-01.json). Continuation of T02/T06, using the current production launcher via -CheckOnly (not edited). Same Huihui Qwen3.8 27B GSQ-RCO IQ3S Vision DFlash2 model, RK8V4, logical context 196608, P4096, C1, FP16 GDN, 24576 MiB host cache, automatic device profile. Current production DFlash2 K7/N24/min-match12. Isolated loopback port and journals.

## Fixed-output screen

Two public-source raw tokenized code review prompts (6857 and 11502 IDs, same source revision and hashes across all arms); 1024 generated IDs per request, greedy temperature zero, seed 42, ignore EOS, uncached. Distinct warmup excluded. Seven successful fresh starts (14 measured requests). K7/K5 paired twice in AB/BA order, with K9 once between the pairs. K5/N15 and no-spec each one subsequent start. All requests completed the exact output budget without allocation failures. A first no-spec start was correctly rejected because --draft-tokens cannot be specified with --spec none; the corrected run removes that argument.

| Arm | Starts | Aggregate decode t/s (median) | Sum wall s (median) | Physical KV tokens | Peak sampled board MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| No speculation | 1 | 75.39 | 31.809 | 382464 | 23528 |
| K5/N15 | 1 | 197.13 | 14.996 | 228032 | 22689 |
| K5/N24 | 2 | 197.15 | 14.967 | 227008 | 22705 |
| K7/N24 (production) | 2 | 176.56 | 16.185 | 227008 | 22706 |
| K9/N24 | 1 | 148.00 | 18.419 | 227008 | 22726 |

Decode aggregate is 2048 / sum of server-reported decode seconds for each start. K5/N24 versus K7/N24: +11.66% decode, -7.53% sum wall; both widths independently reproduced their respective complete output hashes across starts. However every distinct configuration produced a different output hash on each prompt, including the no-drafter reference. The raw output budget does not score code-review task completion or quality. Disabling the drafter also changes physical KV allocation, so it is not an isolated kernel arithmetic comparison. No independent numerical oracle in this screen. No-spec is a diagnostic reference, not a recommended startup configuration. K5/N15 produced no material additional benefit versus K5/N24. K9 slower here. Do not equate the fixed-token speed result with a general task speedup.

## Real Qwen Code feasibility replay

One new K5 archive-disabled run versus the completed K7 control from the preceding live archive report (not a fresh paired/interleaved control). Same launcher/model/executable/CLI/fixture hashes, isolated QWEN_HOME and runtime, temperature-zero request setting, test-only 0.1 auto-compaction threshold, read-only plan mode. The configured draft width is the sole server flag difference other than isolated journal path; session IDs, working directories and execution time necessarily differ. Same three tasks: read synthetic arithmetic helpers, output a literal 32-entry squares dictionary, regenerate it. The reducer checked AST/literal values without executing code and verified one read_file call, six normally terminated streaming requests, no request errors/permission denials, two explicit chat compression records, three correct final answers, matching final-answer hashes and unchanged fixture contents per arm.

| Metric | K7 control | K5 |
| --- | ---: | ---: |
| CLI wall s | 45.9580 | 48.5321 |
| Output tokens | 4750 | 5197 |
| Max prompt | 32271 | 32459 |
| Prefix cache hits (sum) | 27499 | 27497 |
| Successful streamed requests | 6 | 6 |
| Correct final tasks | 3 | 3 |
| Compactions | 2 | 2 |

K5 wall +5.60%, output tokens +9.41%. The intermediate reasoning/compaction trajectories differ; same final-answer hashes do not imply equal workload. This is one feasibility comparison, not a statistical qualification. The observed fixed-token gain did not translate into a faster end-to-end session in this comparison.

## Disposition

Keep current K7/N24 defaults and stable launcher unchanged. K5 remains a candidate for fixed-output decode, not a proven real coding throughput improvement. Next use more diverse, scored long-context agent tasks, multiple fresh interleaved pairs, and exact greedy divergence diagnosis before recommending a different draft width. Full 196K concurrent/cancel regression coverage and clean candidate release validation remain outstanding. Raw harnesses/logs retained locally under C:/coding/ninfer-codex-deps/roadmap-huihui-decode-20261201 and roadmap-qwen-live-k5. No runtime source, production settings, binaries, or release changed.