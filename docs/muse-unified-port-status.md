# Unified Muse runtime port - work in progress

Not a release candidate. The existing stable tag and production worktree remain
untouched. The goal is the existing ninfer-serve.exe, not a second runtime.

Upstream reference: e660560525a74ac04f491202f208b58a817c48e3.

Verified so far:
- Converter parent: 571 Python tests passed, 2 skipped.
- v4 prerequisite branch: complete Windows ninfer-serve.exe build (1355 steps).
- Native MSVC object compilation: Muse config, model, executor, KV format,
  MuseGlimmerCore, engine dispatch, DFlash2 drafter and DSpine runtime.
- Native SequenceCore initially failed on missing context store APIs; those
  APIs were added and a full native build is running. Final link unverified.
- Added unexecuted tests for padded DFlash2 logits and context image identity.

Ported dependencies: DFlash2 padded heads and opt-in proposal trees; coupled
candidate selection while leaving fork-specific tiled top-k untouched; Muse
vision cache identity; sealed KV kernels; GGUF sliding attention span; shared
context-cache identity and session record integration. All need runtime and
regression qualification.

Remaining:
- Finish full build, address CUDA and link errors.
- Complete fractional Q4/RowBlocks artifact and linear kernel support; QType
  IDs are reserved only, not registered in the C++ artifact parser. Do not
  advertise fractional Q4 as supported yet. First target is the IQ4_XS file.
- Review context-cache sharing/LoRA isolation and run added regressions.
- Integrate/verify server CLI and ATEM frontend, test actual Muse v4 artifact
  including DFlash2, streaming, tool calls, vision and 204800-token config.
- Run same build on existing Qwen4 model and measure regression.
- Merge and release only after successful qualification.

Local logs: work/muse-native-compile4.log, muse-native-compile5.log,
muse-native-full.log.

## Follow-up native patch

- Targeted fix6: 11/11 steps incl. all 9 failed translation units, no compiler errors.
- Added Muse-specific server CLI options and validation, avoiding silent use on other families.
- Added Muse kernel, vision, frontend and artifact geometry tests; not run yet.
- Logs: work/muse-native-fix6.log and muse-native-full2.log.
