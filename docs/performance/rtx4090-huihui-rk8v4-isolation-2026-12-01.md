# RTX 4090 Huihui: graph/GDN isolation and RK8V4 hybrid cache qualification

2026-12-01; continuation of the [greedy divergence follow-up](rtx4090-huihui-divergence-release-followup-2026-12-01.md). Native Windows/WDDM, RTX 4090, same Huihui Qwen3.8 27B GSQ-RCO IQ3S Vision DFlash2 artifact. Candidate libraries a6854c9d9, pre-sync fork control a5a9733db. No production binary, launcher or model changes.

## Native greedy divergence isolation

Recompiled the public Engine diagnostic against the same candidate libraries with two optional diagnostic environment switches. Same 11502-ID scheduler fixture, context 196608, fixed physical KV227008, RK8V4, C1, P4096, N0, hybrid cache, Vision overlay. Each arm generated 256 IDs with and without logprobs. All within-arm repeats are exact. Four new native starts/eight requests.

| Pair | First differing output token (1-based) | K0 chosen ID / logprob | K7 chosen ID / logprob |
| --- | ---: | --- | --- |
| Original FP16 GDN, graph auto | 37 | 6761 / -1.67275429 | 791 / -1.66676140 |
| FP16 GDN, graph off | 37 | 6761 / -1.67275429 | 791 / -1.66676140 |
| FP32 GDN, graph auto | 65 | 321 / -1.20186043 | 1179 / -1.27306175 |

Graph-off results match the original complete 256-ID sequences and first-divergence logprob rows exactly. CUDA Graph capture/replay is not necessary for this reproduced difference. With FP32 recurrent state both trajectories change, and the same-prefix top-two margins at token 65 are 0.03704071 (K0) and 0.00160408 (K7). Higher state precision does not eliminate route-dependent ranking changes. No independent high-precision oracle or specific causal kernel identified; no change to default GDN state precision recommended.

## RK8V4 real-model tests

Existing DFlash2 integration CTest passed in 5.85s (K7, graph on, optimized head, B2, int8 cache, one snapshot slot, fixture defaults). This is an actual-artifact integration test, not the production launcher profile.

The hybrid prefix test's KV parser previously lacked rk8v4. Four initial attempts failed before engine initialization with "unknown NINFER_HYBRID_KV_DTYPE rk8v4"; these are test-harness errors, not runtime failures. Added the missing enum mapping only, without modifying assertions or tolerances. Independently compiled the modified test source with existing native libraries, in separate executable paths for candidate and pre-sync control. Set NINFER_TEST_ARTIFACT to Huihui, NINFER_HYBRID_KV_DTYPE=rk8v4 and NINFER_HYBRID_GDN_FP16=1; each scenario fresh process.

| Scenario | Candidate | Pre-sync control |
| --- | --- | --- |
| restore-exact-dflash2 | PASS | Not rerun |
| drafting-off-dflash2 | PASS | Not rerun |
| persist-dflash2 | PASS | Not rerun |
| shared-prefill | FAIL | FAIL |
| shared-prefill, FP32 GDN | FAIL | Not rerun |

Candidate and pre-sync control FP16 shared-prefill diagnostic lines match exactly, including all four reads, all reused counts (383), selected IDs and reported logprob differences. First shared read selects 9175 rather than 9405 in the alone reference; maximum observed logprob change across four reads 0.869694. FP32 GDN candidate produces matching selected IDs for all four reads, but max logprob change 1.382; the existing tolerance still fails. Do not equate exact selected tokens with a passed numerical oracle. The persistence test passed its assertions; shutdown also logged an abandoned final cache save, so this is not a guarantee of persistence under arbitrary shutdown conditions.

Raw local diagnostics: C:/coding/ninfer-codex-deps/roadmap-qwen-logprob-isolation, roadmap-hybrid-rk8v4, roadmap-hybrid-rk8v4-control and roadmap-release-dflash2-real-followup.log. The diagnostic source now accepts ROADMAP_GRAPH_OFF and ROADMAP_GDN_FP32 as presence-based environment toggles for isolated manual experiments; unset for the original baseline. The new selector can be used in the ordinary hybrid CTest after rebuilding its target.

## Disposition

Release gate remains open. Test harness coverage expanded to production KV codec, no new sync regression detected in this specific shared-prefill comparison. Exact kernel isolation, higher-precision oracle, wider release-suite failures, Inkling numeric gate and full long-session qualification remain pending. Keep #74 and #75 draft; no production defaults altered.
