# RTX 4090: complete WaveCut master sync and validation

Upstream master a30a990d16da5bb0063cc6f0d7b82060c12daadc merged into the fork's sync branch at e124cc86fb79c5d0f1eabe02e9148890a0223130. Five additional upstream commits after 7c555300, including PRs #605 and #606; 23 changed files, zero merge conflicts, zero missing upstream commits at fetch time. Prior fork commits (including a212546cb Rank-1 activation-plan compatibility and the opt-in Qwen shared-prefill correction) are retained. The published RC1 and production stable launcher were not changed.

## Build and tests

Normal incremental native Windows CMake/Ninja Release build, CUDA 13.4.92, SM89, completed successfully. Build identifier: rtx4090-v0.1.9-sync-a30a990d+rtx4090-v0.1.8-293-ge124cc86f. CLI help exposes --loop-cd-mode hidden|logits|adaptive. Binary SHA256 a42a8a599dd526baf373c546cfe8b463beed210645ec3e85d36487dc9780e541; runtime DLL 3e744e5ad26818c45943c4004553f5a54d9d1d4b929c641b1485ff18036a26e3; kernels DLL ad3ffe4e850963c48370cae8e1a0afbafafb01f24b4a24d7b43a1e6dad61cf19.

13 targeted CTest executions (12 distinct tests), all passed, no skips:
- Public API, CLI options, serving options, Qwen reasoning loop, LoopCD CUDA kernel oracle, target logprobs, DFlash2 ops, speculative round: 8/8 (73.26 s).
- Real Inkling 2 artifact with DSpark: LoopCD fixed/adaptive oracle and graph/drafter checks passed (10.01 s).
- Real Inkling 2 artifact with DFlash2: same test passed (10.00 s).
- Real Huihui Qwen DFlash2 and RK8V4/FP16 GDN shared-prefill with NINFER_EXPERIMENTAL_SHARED_PREFILL_ARITHMETIC=1: 2/2 (12.53 s).
- Experimental Inkling Rank-1 artifact shared-prompt real test: passed (7.08 s).

## Current Huihui launcher smoke

Same production arguments read with -CheckOnly (196608 context, RK8V4, C1, DFlash2 K7/N24, P4096, FP16 GDN, 24576 MiB host cache); isolated port, candidate executable, uncached fixed output of 512 IDs. All three prompt and output token hashes exactly match the historical published RC1 run.

| Task | RC1 historical wall s | New sync wall s |
| --- | ---: | ---: |
| 32768-token fixed fixture | 9.6612 | 9.4087 |
| MMQ review | 4.3892 | 4.2947 |
| Scheduler review | 6.9734 | 6.7067 |
| Total | 21.0239 | 20.4101 |

This is a single smoke run against a historical reference, not a statistically qualified performance comparison or an agentic quality test. The fixed fixture is repetitive. No general speedup claim. LoopCD-Logits and Adaptive are new Inkling options, not supported by the current Qwen model. Defaults remain unchanged.

Raw local logs: C:/coding/ninfer-codex-deps/wavecut-a30a990d-sync-build.log, wavecut-a30a990d-sync-ctest.log, wavecut-a30a990d-loop-cd-real.log, wavecut-a30a990d-loop-cd-dflash2.log, wavecut-a30a990d-qwen-regression.log, wavecut-a30a990d-rank1-real.log and wavecut-a30a990d-huihui-smoke.

## Disposition

Integration and selected real-model validation successful. Keep PR #74 draft; full release suite, broader numerical qualification, clean rebuild and packaging for a subsequent RC remain separate tasks. No stable deployment, no change to the user's startup profile and no new release published.
