# Unified Muse runtime port - work in progress

This branch is NOT a release candidate. It contains the upstream Muse model and
SequenceCore implementation, connected to the existing engine dispatch without
replacing Qwen4's executor. CMake configuration succeeds; the native objects do
not yet compile. The converter-only parent passed 571 Python tests (2 skipped).

Source upstream: e660560525a74ac04f491202f208b58a817c48e3.
Local compiler diagnostics: work/muse-native-compile.log.

Remaining compatibility work:
- Port DFlash2 head padding (including all geometry and allocation consumers).
- Add GGUF format detection and row-block numeric layouts to the C++ schema,
  keeping existing v3/v4 model semantics.
- Reconcile VisionEmbeddings and Muse ATEM frontend/processor without removing
  fork-specific reasoning-loop logic.
- Reconcile SequenceCore context-image, LoRA, sealed-KV and paged-cache APIs
  with the fork's existing cache, memory and scheduling behavior.
- Compile and link the existing ninfer-serve target, NOT a second server.
- Run smoke tests on Muse and existing Qwen4 artifacts, vision, streaming,
  tool calls, DFlash2, 204800-token configuration; then measure regressions.
- Only after qualification, merge and create the next stable release.

The existing stable tag and production worktree are unaffected.