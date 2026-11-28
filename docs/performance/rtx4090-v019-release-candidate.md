# RTX 4090 v0.1.9 release candidate — upstream synchronization

Status: development candidate; not a stable release or a validated binary.

This integration merges upstream master 4d26602349a95c9de2684219b85ae092c5c7a0f9 into the fork, retaining the existing native SM89 code, Rank-1 conversion and runtime support, monitor and reorganized experiment tooling.

## Upstream changes

- Request parking on Device KV pressure and improved checkpoint capacity; prefill pacing at high concurrency.
- Router model draining/switching; decoding-only watchdog.
- Up to 64 ordinary decode requests for supported model families, including Inkling 2; block drafter restrictions remain model-dependent.
- Wide host/disk expert CPU-share routes; ternary small-T schedules and calibrated GPU profiles.
- MTP alignment and host embedding selection at higher concurrency; Gemma 4 DFlash/DSpark components.
- Upstream correctness tests for wide decode, expert delivery and request scheduling.

## Conflict policy

Default growing-KV-lease operation uses upstream parking. For hybrid-cache experiments only, setting NINFER_SM89_LIVE_CONTEXT_REPLAY=1 before engine creation selects the existing fork-specific one-shot replay instead of parking. Do not mix the two policies. Its narrow eligibility and retry limit are unchanged. The legacy cache retains upstream behavior. The Windows per-case expert-delivery runner is preserved, including the new routed=10 CPU-share cases. The real hybrid scenario array includes both the fork's DFlash2 persistence case and upstream lease-park case.

## Release gate

- Native SM89 Windows build and package integrity.
- CPU and CUDA regression tests, particularly admission, paging, pressure replay, lease parking, expert delivery and Inkling Rank-1.
- Real-model smoke tests: Qwen3.8, premerged Inkling AtomicChat Modern and guarded Rank-1, Bonsai.
- Verify monitor and API compatibility; evaluate actual multi-request performance separately.

Existing published benchmark numbers still describe their original artifacts and runtimes. No v0.1.9 throughput or compatibility claim is made before qualification. Keep v0.1.8 as the stable download until these gates pass.
