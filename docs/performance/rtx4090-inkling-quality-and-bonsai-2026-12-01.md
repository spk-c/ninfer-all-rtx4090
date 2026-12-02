# RTX 4090 Inkling numerical diagnosis, LoopCD and Bonsai pilot

2026-12-01; continuation of the native Windows SM89 roadmap in [fork PR #74](https://github.com/spk-c/ninfer-all-rtx4090/pull/74). Exact candidate runtime a6854c9d9, native fork control a5a9733db, released v0.1.8 runtime 71b5582b where indicated. No runtime, launcher, release or production default change. Sanitized full-precision measurements, task definitions, hashes and window results: [JSON](rtx4090-inkling-quality-and-bonsai-2026-12-01.json).

## T04: exact-input native full-vocabulary logits

The previous RK4V4 screen diverged at output token 5 for 15,360 prompt IDs. A direct native Executor probe was compiled and linked separately against each already-built source tree's own static model/runtime/kernel libraries with the MSVC/CUDA SM89 flags from the existing wide-decode real-test target. No library or original test was replaced. Both builds loaded the same resident Inkling GSQ-RCO IQ3_S target, C1, logical 65,536, P2048, RK4V4, CUDA graphs, no drafter. The prompt was the exact first 15,360 IDs of the previous WDDM fixture, then the four shared greedy IDs were teacher-forced individually. Each of five full BF16 logit rows (200,058 public tokens) was captured twice in each build; repeats were bit-exact within both builds.

| Output position | Control top-1 ID | Candidate top-1 ID (ascending ID tie order) | Control margin | Candidate margin | KL(control || candidate) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 7 | 7 | 8.875 | 8.125 | 0.00005380 |
| 2 | 1374 | 1374 | 3.000 | 3.250 | 0.00420688 |
| 3 | 165746 | 165746 | 3.250 | 2.625 | 0.01804804 |
| 4 | 5 | 5 | 6.875 | 6.875 | 0.00000905 |
| 5 | 158366 | 154957 | 0.125 | 0.000 | 0.02570921 |

At position 5, control logits for IDs 158366 / 154957 are 28.375 / 28.250; candidate logits are 28.500 / 28.500. ID 152672 is tied with 154957 for second on the control. The direct probe reproduces the first four top-1 IDs and the fifth-token tie consistent with the earlier serving divergence. Raw uncentered relative L2 differs by 5.24–7.17% across the five rows; full-vocabulary KL is at most 0.02571 nats. These are actual arithmetic differences, not random sampling. A low-margin decision can flip without a measured task-quality regression; neither raw L2 nor this single distribution comparison is an independent high-precision oracle.

The reusable diagnostic source is [teacher_forced_logits.cpp](../../bench/inkling2/teacher_forced_logits.cpp). Its arguments are ARTIFACT IDS PROMPT_LEN CHUNK OUTPUT, where IDS contains the prompt followed by up to 32 forced token IDs separated by whitespace. It verifies repeat equality and emits contiguous little-endian BF16 rows on the tested Windows x64 platform. Compile separately for each source revision with that revision's native model runtime libraries (locally reused the compile and link commands reported by Ninja for ninfer_inkling2_wide_decode_real_test, substituting only source/object/output names and using the VC x64 environment). This is a manual diagnostic, not yet a CMake or CI target. The dependency-free [comparison helper](../../bench/inkling2/compare_teacher_forced_logits.py) was exercised on the two actual captured files and reproduced all earlier row metrics and hashes exactly:

```powershell
py -3.11 bench/inkling2/compare_teacher_forced_logits.py control.bf16 candidate.bf16 --vocab 200058 --domain 200058
```

Local raw fixture, probe binaries, compiler commands and BF16 files: C:/coding/ninfer-codex-deps/roadmap-inkling-logits. Fixture comes from the previously described WDDM public-source corpus and the four control continuation IDs; exact fixture and raw hashes are recorded in the JSON. No raw model logits are needed in the public report. Next: isolate relevant upstream merges with this probe and validate against an independent numerical oracle/representative scored tasks. The causal commit is still unknown.

## T07: LoopCD quality pilot

Fixed sixteen hand-authored code-reading multiple-choice tasks (Python, SQL, JavaScript and C++), exact-letter scoring; no generated code executed. Same Inkling artifact, candidate, RK8V4, C1, 8192 logical context, DSpark K5, temperature zero, seed 42, thinking budget 1024, generation budget 1536. One fresh start per omega, identical tasks and options; 32 completed requests, all stopped normally.

| Omega | Correct | Completion tokens | Reasoning tokens | Total measured request wall (s) |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 16/16 | 4786 | 4674 | 20.500 |
| 0.3 | 16/16 | 5164 | 5052 | 21.765 |

Both arms reach the ceiling; this does not establish pass@1 on code generation or difficult agentic work. Omega 0.3 produces about 7.9% more completion tokens and 6.2% higher observed total request wall time, single order and seed.

Native causal perplexity on a fixed code-text slice: first 24,000 decoded characters of the checked-out held-out own_code/00.txt, then CRLF normalized to LF, UTF-8 no BOM, 23,465 bytes, SHA-256 d8ef99fdd4e51bfa6bc48ad95f79ddaba8be9e80950ac8759e861e888c9cf445. Context 2048 / stride 1024; same file on every arm. Native evaluator, text component, six windows and 6,939 scored tokens for Inkling.

| Candidate RK8V4 | Mean NLL | PPL | PPL vs omega 0 |
| --- | ---: | ---: | ---: |
| Omega 0 | 0.924122 | 2.519656 | — |
| Omega 0.1 | 0.926134 | 2.524728 | +0.20% |
| Omega 0.3 | 0.932666 | 2.541274 | +0.86% |

Retain omega 0. Perplexity is not reasoning quality; no general rejection of LoopCD or adaptive LoopCD-Logits, which was not tested. Revisit only with a harder scored workload and explicit quality/time criteria.

Separate build comparison on the same text and window protocol, RK4V4, LoopCD off: released v0.1.8 PPL 2.527645, candidate 2.526883 (-0.030%). This short corpus shows no average PPL regression, but stable is not the exact fork-source control and these windows do not reproduce the 15K logit fixture. Do not waive long-context or task-quality gates.

## T09: local Bonsai practical-artifact pilot

Both available Bonsai 2.5 27B artifacts scored the same LF text on the candidate RTX 4090, RK4V4, FP16 GDN, 2048/1024 windows: 5,992 scored tokens across five windows. A live tokenizer check returned identical 5,993 input token IDs for both artifacts (SHA-256 recorded). In addition, one fresh serving start per artifact, MTP K3, ngram15, C1, logical 8192, P2048, excluded 1K warmup; three fixed uncached 4096-ID prompt slices and 256 greedy output IDs per request. All six requests completed; all input hashes match pairwise. Outputs differ across artifacts, as expected for different encoded weights; this is not an output-equivalence claim.

| Metric | PQ2_0 | PTQ1_0 |
| --- | ---: | ---: |
| Model file bytes | 7,916,473,344 | 6,625,487,872 |
| Loaded text weights (reported GiB) | 6.70 | 5.52 |
| Code PPL | 3.714687 | 3.715158 |
| Median prefill tok/s | 6,873.72 | 4,909.73 |
| Median decode tok/s | 257.79 | 227.17 |
| Median request wall s | 1.610 | 1.968 |

PQ2_0 has about 40.0% higher median prefill, 13.5% higher median decode and 18.2% lower wall time in this short screen; PPL differs by only 0.013%. PTQ1_0 uses less memory. Practical artifact comparison, not a pure quantization ablation; single process per arm, fixed order, short contexts, no coding-task pass@1. Different model families have different tokenizers (Inkling versus Bonsai), so their raw PPL values must not be used as a model ranking. No RTX 4070 Ti test was performed and 128K feasibility there is not qualified. The requested alternative Qwen UD-Q3_K_XL is not present locally.

## Disposition

T04 has a reproducible native logit diagnostic, T07 has initial negative/default-preserving evidence, and T09 has a matched local Bonsai screen. No new runtime optimization is claimed. Exact causal merge isolation, broader Qwen correctness/agent benchmarks, long drafter validation, harder scored tasks and alternative Qwen artifact remain open. T08 depends on an isolated compatible upstream paging branch. Keep PR #74 draft and the published release unchanged.
