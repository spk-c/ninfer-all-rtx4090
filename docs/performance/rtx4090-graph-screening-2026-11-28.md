# RTX 4090 CUDA Graph allowance

Related: [#56](https://github.com/spk-c/ninfer-all-rtx4090/issues/56), merged telemetry correction [#64](https://github.com/spk-c/ninfer-all-rtx4090/pull/64).

The conservative SM89 default remains in effect. An explicit allowance changes automatic KV sizing, and on WDDM the net CUDA free-memory delta during graph preparation varies between otherwise matched starts.

## Published v0.1.8 on Windows WDDM

The test host used an RTX 4090, Windows 10 Pro 22H2, driver 621.40, a Ryzen 9 9950X3D, and the published SM89 build at `71b5582bc7b8` (CUDA compiler 13.4.92, reported runtime 13.5). The artifact was Huihui Qwen3.8-27B GSQ-RCO IQ3_S Vision DFlash2.

The near-limit case uses DFlash2 K5, C2, a 176,128-token logical context, n-gram width 15, RK4V4, FP16 GDN, a 1,024-token prefill chunk, automatic KV capacity, and 1,024 MiB KV headroom. It prepares six context classes for each combination of batch size 1–2 and neural or copy proposals, for 24 classes. Two fresh starts per arm ran in default / 768 MiB / 768 MiB / default order. Each start served two simultaneous short chat requests (57 tokens each) and two simultaneous long chat requests (174,105 tokens each). All 16 replies were exactly `OK`, with no cached tokens or allocation errors. The server used its default serial prefill admission.

| Arm in run order | Net graph delta (MiB) | Physical KV tokens | Ready CUDA free (MiB) | Sampled board peak (MiB) | Startup to health (s) | Short pair (s) | Long pair (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Default, 1,920 MiB | 145.5 | 307,008 | 2,327.8 | 22,532 | 5.515 | 0.094 | 141.047 |
| 768 MiB | 405.2 | 374,400 | 1,131.4 | 23,222 | 5.015 | 0.110 | 149.421 |
| 768 MiB | 155.5 | 374,400 | 1,175.8 | 23,202 | 5.047 | 0.110 | 149.234 |
| Default, 1,920 MiB | 248.3 | 307,008 | 2,197.5 | 22,093 | 4.875 | 0.110 | 139.265 |

Pair duration is the slower of the two client requests. The smaller allowance added 67,392 physical KV tokens (21.9%). The long pairs took 5.8–7.3% longer across the observed cross-arm comparisons. The 2-token replies provide little sustained-decode evidence. CUDA free memory and 250 ms sampled board usage measure different things. The large spread in preparation deltas limits the margin that can be inferred from these starts.

### Topology sweep

The [per-start evidence](rtx4090-graph-v0.1.8.json) records the release, launcher, runtime DLL, kernel DLL and model hashes, startup and request timings, CUDA free memory, board peaks, KV capacity, and response hashes. Each cell represents a serving configuration at the indicated logical limit. Its text requests used distinct short and roughly 8.2K-token prompts with the llama.cpp completion endpoint, temperature 0, prefix reuse disabled per request, and exactly 64 generated tokens. C2/C4 cells enabled `--concurrent-prefill` and submitted a third, mixed-length group to exercise prefill alongside decode. The two flat-graph cells used adaptive DFlash2.

The matched starts ran default / override / override / default. Most overrides used the larger of half the default reserve or the first default capture's positive measured delta plus 256 MiB rounded up to 64 MiB. The fixed MTP cell used two default starts followed by an explicit 128 MiB pair. The Vision cell has two default starts because one graph measurement was unavailable and the margin formula left no smaller override. The first K5/C4 cell resolved to n-gram width 15 from the server default. A separate cell explicitly set width zero.

| Backend and route | K / C | Logical limit | Copy width | Default / override (MiB) | Net graph delta, default / override (MiB) |
| --- | --- | ---: | ---: | ---: | ---: |
| DFlash2 | 5 / 4 | 65,536 | 15 | 3,840 / 1,920 | 579.3–584.7 / 402.2–446.4 |
| DFlash2 | 7 / 1 | 131,072 | 15 | 960 / 480 | 123.8–126.6 / 120.9–126.3 |
| DFlash2 | 9 / 2 | 176,128 | 0 | 960 / 480 | 146.6–150.4 / 152.0–275.2 |
| DFlash2 | 11 / 4 | 131,072 | 15 | 3,840 / 1,920 | 603.9–604.1 / 444.1–481.9 |
| DFlash2 | 15 / 2 | 65,536 | 15 | 1,920 / 960 | 183.7–264.9 / 175.7–221.2 |
| MTP fixed | 5 / 2 | 65,536 | 0 | 172 / 128 | 24.0–24.5 / 11.6–153.9 |
| MTP adaptive | 7 / 4 | 131,072 | 15 | 2,320 / 1,160 | 312.2–347.4 / 195.5–369.1 |
| DFlash2, buckets and Vision overlay | 5 / 1 | 65,536 | 0 | 480 / — | unmeasured, 25.8 / — |
| DFlash2, buckets and flat draft | 7 / 1 | 131,072 | 0 | 960 / 480 | 135.9–188.9 / 143.2–188.5 |
| DFlash2, buckets and flat target | 7 / 1 | 176,128 | 0 | 960 / 480 | 19.2–175.2 / 74.7–196.9 |
| DFlash2 | 5 / 4 | 65,536 | 0 | 1,920 / 960 | 225.0–233.3 / 106.6–274.0 |

The flat draft and flat target runs each warmed six flat profiles with zero fallbacks (30 and 126 sites respectively). Both Vision starts served the PNG fixture and returned `OK`. CUDA reported more free memory after graph preparation in one of those starts, so its net expense is unavailable. The largest positive net delta was 604.1 MiB for K11/C4 with copy width 15. The largest observed delta per planned DFlash2 class was 22.9 MiB for K9/C2 without copies. The 24 MiB pricing used on other capabilities would leave just 12.8 MiB beyond the 275.2 MiB sample for all twelve of that cell's classes. The explicit 480 MiB arm left an observed 204.8 MiB margin in the same start.

Adaptive MTP K7/C4 produced a different token sequence for one 8.2K-token request on the second default start. Both overrides matched the first default on that request. The source of that baseline variation is unresolved, so the cell does not establish exact output equivalence.

All 42 topology starts served their requests with no allocation error. Ten of eleven cells reproduced the same token IDs at every start, covering 292 text completions in total. The smaller allowances increased physical KV capacity by 2,432–112,384 tokens (0.5–69.1%) and reduced ready CUDA free memory in every matched cell. Across the two-start cross-arm comparisons, 8.2K-token group duration ranged from 7.6% shorter to 46.7% longer, and mean per-request decode throughput ranged from 36.9% lower to 22.1% higher. The largest slowdown was fixed MTP. Its 128 MiB override also exceeded its reservation by 25.9 MiB in one start and emitted the engine's budget warning. The observed headroom and throughput do not support adopting a lower default.

## Development build reference

Candidate source `1b5313ad`, binary/model hashes and NVIDIA driver 621.40 are recorded in [the aggregate JSON evidence](rtx4090-graph-screening-2026-11-28.json). Each cell used one independent server start, DFlash2, RK4V4, prefill 1024, n-gram disabled, configured 32,768 context and concurrent synthetic 5,303-token prompts. All replies were exactly OK.

| Concurrency | Draft K | Allowance MiB | Net observed MiB | Physical KV tokens | Ready free MiB | Exact replies |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 5 | 256 | unmeasured | 405120 | 881 | 1/1 |
| 1 | 5 | 384 | 49.62 | 397632 | 815 | 1/1 |
| 1 | 7 | 256 | 44.00 | 404800 | 847 | 1/1 |
| 1 | 7 | 384 | unmeasured | 397312 | 860 | 1/1 |
| 2 | 5 | 256 | 106.00 | 382272 | 818 | 2/2 |
| 2 | 5 | 384 | 106.00 | 374784 | 767 | 2/2 |
| 2 | 7 | 256 | 114.38 | 381632 | 775 | 2/2 |
| 2 | 7 | 384 | 250.01 | 374144 | 792 | 2/2 |
| 4 | 5 | 256 | 231.94 | 336512 | 598 | 4/4 |
| 4 | 5 | 384 | 398.04 | 329024 | 602 | 4/4 |
| 4 | 7 | 256 | 232.00 | 335232 | 672 | 4/4 |
| 4 | 7 | 384 | 311.82 | 327744 | 641 | 4/4 |

All 12 groups completed, but two legacy zero net deltas are ambiguous and one positive delta (C4/K5, 398.04 MiB) exceeds the 384 MiB allowance. Physical KV capacity is not usable logical context. The net observation is device-wide and cannot isolate CUDA Graph allocations. No default reduction follows from these results.

## Remaining qualification

The v0.1.8 measurements represent one model and one Windows WDDM host. The topology sweep covers production graph preparation at the configured limits with shorter requests. The only near-limit requests used serial prefill admission, so overlapping near-limit requests and broader rollout remain unqualified. A default change also needs stable adaptive MTP output comparisons, usable Vision graph telemetry, and evidence on the current source revision. The serving setting and Windows host-KV rejection remain as shipped.
