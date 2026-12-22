# Unified Muse runtime port - work in progress

Not a release candidate. The existing stable tag and production worktree remain
untouched. The goal is the existing ninfer-serve.exe, not a second runtime.

Upstream reference: e660560525a74ac04f491202f208b58a817c48e3.

Verified so far:
- Converter parent: 571 Python tests passed, 2 skipped.
- v4 prerequisite branch: complete Windows ninfer-serve.exe build (1355 steps).
- Native MSVC object compilation: Muse config, model, executor, KV format,
  MuseGlimmerCore, engine dispatch, DFlash2 drafter and DSpine runtime.
- Full native build 1 attempted; nine translation units failed. All nine then compiled in the targeted fix6 build. Full incremental build 2 running; final link unverified.
- Added unexecuted tests for padded DFlash2 logits and context image identity.

Ported dependencies: DFlash2 padded heads and opt-in proposal trees; coupled
candidate selection while leaving fork-specific tiled top-k untouched; Muse
vision cache identity; sealed KV kernels; GGUF sliding attention span; shared
context-cache identity and session record integration. All need runtime and
regression qualification.

Remaining:
- Finish full build, address CUDA and link errors.
- Fractional Q4/RowBlocks parser, geometry and CUDA linear dispatch are now wired. Compilation and oracle tests are pending; first actual model target is the IQ4_XS file.
- Review context-cache sharing/LoRA isolation and run added regressions.
- Verify server CLI and ATEM frontend, test actual Muse v4 artifact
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

## Shared frontend and NVFP4 follow-up

- Full native build 2 reached the final server link; the missing symbols were Muse media-cell geometry and NVFP4 row decode. The Muse frontend test also exposed an absent Muse chat dialect.
- Ported Muse ATEM chat/rendering, tokenization, output routing, image/video processing and prompt layout, retaining existing Inkling and Qwen branches; added grouped video sampling and optional per-frame transform.
- Ported NVFP4 row decode while retaining the existing Ampere/Ada linear dispatch. The targeted NVFP4 CUDA object, Muse frontend test object, chat template, output session, frontend and tokenizer compiled.
- Fixed five remaining source-level integration issues in media preprocessing and layout. The full3 build compiled the formerly failing processor, prompt layout and decoder objects; final executable and runtime tests pending.
- Both converted IQ4_XS Muse v4 artifacts are on the RTX 4090 test host. Do not mark the port stable until actual inference and Qwen4 regression qualification.
- Current build log: work/muse-native-full3.log (427 incremental steps including ninfer_tests).

## Windows RTX 4090 integration qualification (2026-12-22)

- Unified server and test bundle fully linked (MSVC 14.44 / CUDA 13.4, sm89).
- Six focused tests passed: artifact reader, context image store, serve options, Muse frontend, Muse CUDA kernels and Muse vision kernels.
- Fixed Jinja sameas/unique and ATEM grammar; FP8 row scales now allocate storage at head dimension 128. Existing nine C++ frontend/config tests passed, and the Python chat-template comparison passed on Python 3.11 (six tests).
- Host embedding placement enabled for Muse, including automatic host selection by the existing model suitability check.
- Muse real load reached 19.3 GiB of weights, then failed on the old packed vision attention geometry. Packed dense attention now supports 64, 72, 96 and 128 dimensions; the independent FP64 oracle suite reports PASS (including Muse interleaved/windowed shape).
- Real-model smoke tests are queued: Muse 32K, Swift Qwen4 32K, Muse configured 204800. No stable release until verified.
- Test logs under work: muse-native-full8.log, muse-native-ctest8.log, muse-frontend-regression.log, muse-template-python311.log, muse-packed-oracle.log.

### Hardware smoke tests - passed

Exact executable: rtx4090-v0.1.25-12-g3f26fa446, CUDA 13.4.92, sm89.
Same ninfer-serve.exe, RTX 4090, INT8 KV, DFlash2 K7:
- Muse IQ4_XS, 32768 configured context: correct Python answer, 215.8 tok/s decode, TTFT 209 ms, 96/168 draft acceptance.
- Swift Qwen4 UD-Q4_K_XL (Engram + SwiftAgent drafter), 32768 configured context: correct Python answer, 260.8 tok/s decode, TTFT 131 ms, 66/98 draft acceptance.
- Muse IQ4_XS, 204800 configured context: correct Python answer, 192.5 tok/s decode, 3.49 GiB free GPU memory after startup.
- Muse 204800 configuration: forced get_weather(city=Berlin) returned one structured tool call; 224x224 red image was recognized as Red; SSE returned hello and [DONE].
- All 6 focused native CTests and packed attention oracle passed. 9 additional C++ frontend/config tests passed; the tenth Python template test passed separately with Python 3.11 (6 subtests).
- These are short correctness smoke tests, not comparative performance qualification or a full 204800-token input test. Video inference, sustained load and formal release matrix are not yet qualified. Stable promotion requires the release matrix and its approval policy.
