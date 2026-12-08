# RTX 4090 Qwen4 dispatch coverage of the eight SM89 experiments

2026-12-07. RTX 4090 (24,564 MiB, already tensor unlocked), Windows 11 WDDM with hardware-accelerated
GPU scheduling, driver 621.47, CUDA 13.4.92, 450 W limit unchanged. No firmware, clock, voltage,
power-limit or startup-file changes. This report answers the first question of the roadmap: which of
the eight experimental routes the production path actually launches, at which call geometry.

## The expert histogram, measured (roadmap 4.1)

A device counter now answers the question the first attempt got wrong. `count_routed_experts_kernel` adds one
per routed pair into a persistent 512-slot buffer, and it runs on every cached, missing and bank call, so
the sum covers the whole routing. The host reads it only when `cudaStreamIsCapturing` says no graph is
being captured and at most every 64 calls, which is why nothing synchronises in the hot path.

On the 16,384-token cell, with the counter on:

| ledger row | pairs counted | experts used | heaviest expert | share | prefill |
|---|---:|---:|---:|---:|---:|
| `expert_histogram,0,5646861,256,631438,0,1` | 5,646,861 | **256** | 631,438 | **11.2 %** | 10,014 tok/s |
| `expert_histogram,0,4467213,256,499142,0,1` | 4,467,213 | 256 | 499,142 | 11.2 % | |
| `expert_histogram,0,3287565,256,367352,0,1` | 3,287,565 | 256 | 367,352 | 11.2 % | |

Every expert is used, and the heaviest carries **11.2 % of the pairs where an even spread would be
0.39 %** — a 29-fold concentration. That is a real skew, and it is the premise 4.1 needs: expert-parallel
work issued evenly wastes most of its parallelism. The cost is not measurable (10,014 tok/s with the
counter on, against 9,073 and about 8,900 in neighbouring runs).

Whether scheduling on this skew could reach 2 % turns out to be the wrong question, and the launch code
answers it: `launch_moe_matrix` builds `listed = (pairs + J - 1) / J + max_active` tiles and launches
`dim3 grid(rows / launch.I, listed, 1)`, so the work is handed out **per tile**. A heavy expert contributes
more tiles instead of a longer serial run, which is exactly what a histogram-driven scheduler would arrange.
The skew is therefore absorbed for the wide calls, and the remaining exposure is the opposite end: a decode
step with 64 pairs yields about a dozen blocks for 128 SMs, where the block count — not the balance — is the
limit.

So 4.1's premise holds by construction and the measurement does not justify a scheduling change. The lever
that this data does point at is a kernel shape for tiny calls, which is a different task. The counter stays
in the tree behind its switch, because it is what made this answerable.

## An expert histogram read the wrong array and cost 73 % of prefill (roadmap 4.1)

4.1 wants routed work scheduled by an expert histogram, and the precondition is knowing what that
histogram looks like. A host-side counter was added behind `NINFER_EXPERT_HISTOGRAM=1`: on the first wide
call it copies `routing_ids` to the host once, counts per expert, and writes one ledger row. Two things
went wrong, both instructive:

* The row read `expert_histogram,0,32768,16,4096,0,1` — 32,768 pairs spread over **16 distinct values**.
  With 256 experts and eight experts per token that cannot be an expert histogram, so `routing_ids` is not
  the array that carries the expert index.
* Prefill fell from about 8,900 to **2,406 tok/s**: the copy's `cudaStreamSynchronize` sits inside the
  captured graph and serialises it.

The 16 values have a mundane explanation, found at the call sites: the executor passes `run_bank` either
`call.cached_ids` or `call.missing_ids` — the experts already on the device and those that are not — so a
single call sees a subset of the routing, and a bank split narrows it further. The counter was therefore
not wrong about its input; it was counting one slice of the routing.

Both are reverted; the kernel carries a comment saying so, and prefill is back to 9,073 tok/s. The design
constraint for the next attempt is therefore concrete — a device-side histogram over the right array,
with no synchronisation in the hot path — instead of an open question.

## Why 5.1 is not worth building (roadmap 5.1)

The hyper-connection fusion would fold the silu and the sigmoid-weighted mix into one dense GEMM's epilogue.
The profiler already bounds what that can win, because a fusion can only remove the passes it absorbs:
`hc_mix_kernel` measured **2.2 % of kernel time**, `hc_low_kernel` does not reach the top eighteen, and the
two dense GEMMs it would replace are 3.9 % together. So the upper bound is about 2–3 % of kernel time, which
is roughly **1.5–2 % of wall time** — on the threshold, in exchange for replacing a cuBLAS call with a
hand-written tiled GEMM and an epilogue. Under the 2 % rule that is recorded rather than built, and the
number above is why.

## Engram row waits are hidden where they exist (roadmap 8.2)

The table's rows only need hiding when they are not in memory. The executor says so explicitly: it builds
`NgramDraftPrefetch` only when `residency != Ram` (`executor.cpp` line 3361), and `hint_next` returns
immediately under the same condition (line 4196), prefetching deferred rows otherwise. The target
configuration holds the table in RAM (10,986 MiB), so for every cell in this report there are no row waits
to hide, and for `disk` or `ram-hot` the prefetch is the mechanism that hides them.

So 8.2 is provided, and it is idle in the shapes measured here. A disk-residency cell would be the place to
test whether the prefetch actually covers the waits; no such cell exists in this report.

## The dense tile question, answered (roadmap 4.2)

The catalog now carries the four column tiles the dense kernel can force, and the calibrator sweeps them
under their own key. On IQ4_XS, the format this model uses, in microseconds per product:

| width | 16 | 32 | 64 | 128 | compiled route |
|---:|---:|---:|---:|---:|---:|
| 1,536 | 6,029 | 3,677 | 3,114 | **2,789** | 2,671 |
| 2,048 | 7,921 | 4,905 | 4,042 | **3,423** | 3,198 |
| 3,072 | 11,616 | 7,533 | 5,974 | **4,873** | 4,937 |
| 4,096 | 15,758 | 10,619 | 7,930 | **6,681** | 6,680 |

**The widest tile wins at every width**, and the compiled route matches or beats it — so the built-in
choice is confirmed rather than merely unexamined, and no tile change exists that would reach the 2 %
threshold: the next tile down is 20–45 % slower and 16 is 2.3–2.4× slower. nvfp4 was measured first in the
same run and behaves the same way (at 4,096: 20,280 / 12,431 / 10,138 / **8,351** against 8,368 compiled).

That closes 4.2 with an answer instead of a plan, and leaves a calibrator that can re-ask the question on
any other card.

## Two dead ends to a dense-tile measurement (roadmap 4.2)

4.2 needs the per-shape tile choice to be checkable. Neither available route works:

* `ninfer-calibrate --only gguf_matrix_tile --detail` reports **0 keys measured**: the route catalog
  carries `gguf_matrix/<format>` with the single candidate `async` and no tile candidates, so the tile list
  (`kMatrixColumnTiles = {16, 32, 64, 128}`) lives only in the kernel.
* A hand-written profile naming `gguf_matrix_tile/iq4_xs` as 32 and as 64 produced prefill 8,939 / 9,013 /
  8,450 against 9,122 / 9,135 / 8,294 (median −1.3%) — and the ledger showed **identical** `mmq_matrix` rows
  in both arms, always tile 128. The entry was ignored, so that A/B compared one configuration with
  itself; the −1.3% is that cell's noise and says nothing about tiles.

So the dense-tile question stays open until the catalog gains per-tile candidates and a timing path for
them. Recording both failures is what keeps the next attempt from re-deriving them.

## The MoE down-plus-fixed fusion was tried and lost (roadmap 5.2)

The item asks to fold each pair's weighted down product straight into the fixed-point sum. The source
carries both the attempt and its result: `moe_experts_gguf.cu` notes that passes of one, two, four and
eight scored 228–230, 252, 250 and 215–216 tokens/s on an RTX A6000 with Q2_0 device experts and 48-token
windows, and **268–274 "once the down products no longer added each row atomically"**. Separating the
accumulation from the down product — a `down_p` plane plus `accumulate_fixed_vec_kernel`, which is what
runs today — was the faster arrangement, so the fused form is the one that lost.

That measurement is from an A6000 and a different expert format, not this card; re-testing here means
rebuilding the atomic variant, and it would start from a documented negative rather than an open
question. The row is closed with that evidence and the caveat attached.

## Where the time goes, and which level limits it (roadmap 2.2)

2.2 asks which instruction or memory level limits a kernel before a tile changes. This report can answer the first
half from kernel time and only part of the second:

| family | share of kernel time |
|---|---:|
| routed-expert products (three MoE passes) | **44.5 %** |
| sparse attention | 10.9 % |
| hyper-connection kernels | ≈ 7 % |
| `accumulate_fixed` | 2.6 % |

That is enough to know **where** the time goes and is what made 5.1, 5.2 and 4.2 decidable without a profiler. It
does **not** say whether a given kernel is limited by issue rate, by L2 bandwidth or by the shared-memory tile,
which needs the counter-level view. Nsight Compute was collected once on this host and its times were impossible —
**952 calls in 0.18 ms** — so the shares above come from Nsight Systems, which is sound for time but reports no
instruction or memory-level counters. Until a usable Compute collection exists, a tile change on this card is
justified by measurement of the change itself, which is how the dense tile question in this report was settled.

## The upstream reconciliation (roadmap 0.3)

The roadmap added 0.3 on 2026-12-08: reconcile the pinned WaveCut revision before further overlapping work. Done
in a separate worktree so the owner's uncommitted work stayed untouched.

**Range.** `git fetch wavecut 4162eacd3` into `refs/wavecut/pinned` — the #701 merge the roadmap pins —
gives **757 local against 75 upstream** commits. Patch identity reports **49 of 75 already present**; the other 26
were judged one group at a time against the local condition that decides them.

| Disposition | What | Result |
|---|---|---|
| **Ported, tested** | #667 speculative round, #681 scoring restart, #692 ×2 (Windows integer limits, zero pending), #673 idle probe, #672 MoE workspace by expert shape | integration tree builds; 5 + 3 + 19 focused tests pass |
| **Already present** | `ec9acb7` (compiled small-T tiers of 16 Q over 2 KV), `7e2f4eed` (#676 staging event) | this branch already carries both — the latter as `stage_inputs`' wait on `rank.staged` |
| **Measured, rejected** | the read-ahead family (5 commits: L2 read-ahead, batched Q8/BF16 projections, one convolution launch, NVFP4 cache lines, executor wiring) | **+0.25 %** at 16K on three order-balanced pairs |
| **Deferred, reason named** | #697 (assumes the post-#656 graph structure; the hang has not reproduced here), #674/#677/#678 (image-store change plus a persistence format change, whose benefit lands on 8.1's 160–220 ms restore path and cannot be measured before the port), `4478a59` (53 files, 4,642 insertions; its parts form a chain with the 1,306-line executor as the root) | — |
| **Not applicable here** | tensor parallelism, Blackwell tuning, release packaging, new artifacts, sponsor docs | — |

**The two numbers that matter:** with only the surviving ports, **B/A = 0.00 %** on prefill throughput (median
8,110 against 8,110 over three pairs) and the MoE workspace **81 MiB smaller**; the SM89 gain stays **C/B ≈ +3.4 %**
at 16K. The finding the roadmap warned about is therefore quantified: on this card the upstream work adds nothing
to throughput and a small amount of memory, and the local routes carry the gain.

Two details worth keeping: #672's dependency `d328dde0` is **not** in the roadmap's list for the read-ahead group
and was found only because the build failed on `GgufMoeSide::read_ahead`; and #677's `host_cache_sharing` is
absent from this branch, so two ported lines had to be dropped — a disabled scoring cache needs no sharing choice.

## Kernel selection by work and budget is already the architecture (roadmap 6.2)

6.2 asks for four levels of choice — Op support and numerical eligibility, an explicit override, a matching
measured plan, and the compiled default as fallback. All four are in the tree today: a schedule whose type or
shared-memory footprint does not fit is skipped, `DeviceRouteForce` overrides a key, `device_route_schedule`
reads the installed profile the calibrator writes, and an empty answer falls back to the compiled route. That
path allocates nothing per launch and probes nothing synchronously, because the profile is read once.

`test_route_coverage.cpp` already guards the landscape by pinning the set of schedules each Op declares but
never routes to — the "not knowing" failure rather than the "unrouted" one. This session added the missing
evidence for dense tiles: the four column tiles are measurable and the built-in choice was confirmed.

**Both gaps closed.** A band now carries `measured_us` — the compiled route's median when the band keeps the
compiled schedule, the winning candidate's otherwise, and zero for a band no profile measured — written as a
third JSON element and accepted on read (two or three elements). A sweep of `gguf_matrix_tile/iq4_xs` then
stores what it measured:

```
[[128,"",261.1],[129,"64",375.9],[4096,"",5781.5]]
```

The inclusive band bounds give the compiled route at widths 1–128, tile 64 at width 129, and the compiled route
again at widths 130–4,096. Each time is the measurement at that band's last width.

**One gap closed earlier:** `tests/ops/test_device_route_fallback.cpp` now pins the fallback at the level
every Op sees it, host-only and in 0.10 s: an unknown key answers empty, a width past the last band answers
empty, an installed band answers inside its range, and removing the profile returns the compiled route for
every key. Still open: no promoted band carries a recorded value per band.

## Allocated capacity against submitted chunk size (roadmap 6.1)

The engine allocates its prompt buffers once, from `--prefill-chunk`, and `chunk_of` clamps that value into
64…4,096 at construction. The work per step already follows the tokens actually submitted, so 6.1 is about the
**allocation**, and the start-up report puts a number on it:

| `--prefill-chunk` | state | workspace | CUDA graphs |
|---:|---:|---:|---:|
| 128 | 163 MiB | **424 MiB** | 94 MiB |
| 256 | 163 MiB | **817 MiB** | 94 MiB |
| 512 | 163 MiB | **1,603 MiB** | 94 MiB |
| 1,024 | 163 MiB | **1,691 MiB** | 94 MiB |
| 2,048 | 163 MiB | **1,866 MiB** | 94 MiB |
| 4,096 | 163 MiB | **1,542 MiB** | **30 MiB** |

The ladder climbs from 128 to 2,048 and then **drops** at 4,096 — and the drop coincides with the captured
graphs shrinking from 94 MiB to 30 MiB. That is all this measurement shows: the allocation is not a function of
the chunk size alone, graph capture moves with it, and 324 MiB of the 4,096-to-2,048 difference is not graphs.
An earlier reading of this report claimed the 4,096 configuration used 149 MiB less than 1,024; that came from
runs with a different graph capture and is superseded by the six points above.

A short-prompt configuration therefore holds **about 1.1 GiB less** than the 4,096-token one, on a card this
report measured at 94–96 % of its memory in the streamed cells. Two things follow that are worth stating
plainly: the lever is **memory, not throughput** — the per-step work already scales with the submitted tokens —
and the allocation is **not monotone in the chunk size** (4,096 uses 149 MiB less than 1,024 while also
carrying 94 MiB of graphs), so any change here should start by explaining that before it decides what to
separate.

Separating them means re-deriving the buffers when a larger prompt arrives, which invalidates the captured
graphs mid-run; that is the risk the roadmap itself names, and nothing measured here yet justifies taking it.

## The GDN norm-plus-packing fusion: half of it exists, and the missing half is 0.3 % (roadmap 5.3)

The item asks for the normalization to be fused **with the activation packing**, and a reconciliation against
the roadmap corrected the earlier reading: `ops::gated_rmsnorm` fuses the gate and the normalization, but the
packing fusion is a separate pass, `launch_gated_rmsnorm_int8_quantize`
(`vfp4_int8_fused_norm_quant.cu:35`), which turns a 6,144-wide GDN output into int8 codes and scales in the
same kernel — and **no caller in the tree uses it**.

Sized before wiring it: the pass would remove one read and one write of the bf16 activation, which is
`6,144 x T` bf16 per layer — about 50 MB per layer at T = 4,096, 2 GB over 40 layers, roughly **1.5–2 ms of a
460 ms chunk, or 0.3–0.4 %**. Under the 2 % rule it stays unwired, and the arithmetic is written down so the
decision can be re-checked rather than trusted.

## GDN output normalization is already one op (roadmap 5.3)

The item asks to fuse the GDN output's gate with its normalization. It is already fused: `executor.cpp`
calls `ops::gated_rmsnorm(rows_o, g.norm, rows_z, activation, eps, gated_rows, stream)` once per output
span, and that op's contract — `ideal[d, r] = x[d, r] * inv_r * weight[d] * act(z[d, r])` with an FP64
naive oracle and no workspace — is a single fused pass, not two kernels joined at the call site. The
Qwen3.5 family calls the same op from `execution/text.cpp`, and `bench/ops/rmsnorm_bench.cu` benchmarks it
for both forms. There is nothing to implement, so the row is closed with the evidence rather than left
open.

## Quality evidence in one table

Every numerical claim on this branch, what produced it, and the artefact behind it. Nothing here rests
on "the code looks right".

| claim | method | result | artefact |
|---|---|---|---|
| the candidate profile does not move the distribution | teacher-forced logprobs, base against `SPARSE_TUNE + HC_TUNE + HC_FUSE` | max |Δ| = 0 at 164,358, 198,918 and 159,088 tokens | `build-unlock/ci/logprob-run.ps1` runs |
| …nor on a held-out corpus | `ninfer-perplexity`, two domains | 1.875260 against 1.875260 (64,898 tokens); 10.387290 against 10.387290 (65,484) | `profiles/perplexity/…/report.json` |
| …and no single switch hides inside the bundle | each switch alone, `pg19/00.txt` | nine arms all 2.340583 NLL / 10.387290 PPL | table above |
| the sampler obeys its laws | `sampling_laws.ps1` | greedy deterministic, seed reproducible, 6/6 distinct at T = 0.9 and 1.5, `top_k = 1` equals greedy | script output |
| selective KV staging copies exactly what it should | `test_kv_stream.cpp` | the four selected pages staged, nothing else copied, union counter reads 4 | `ninfer_kv_stream_test` |
| each KV format's cost | same corpus, only `--kv-dtype` changed | fp16 PPL 10.383078, bf16 10.386227 (+0.03%), int8 10.387290 (+0.04%) | table below |
| expert placement is numerically neutral | same corpus, device / host / host with half the misses on CPU | 2.340583 NLL, 10.387290 PPL in all three | table below |
| speculative decoding is exact for greedy | same three prompts with and without `--spec dflash2` | all three answers identical | `spec_exactness.ps1` |
| streamed KV is output-neutral | same slice and context, `--kv-resident 8192` against `2048` (streaming confirmed by the engine log) | 2.256461 NLL / 9.549237 PPL in both | table below |
| the prefix cache is neutral and not stale | same prompt twice, then a changed one | repeat identical, changed prompt differs | `cache_neutrality.ps1` |
| functional coding | four function-writing tasks, answers executed against their tests | **4/4 pass** | `agentic_grade.py` |
| the whole suite still passes | `build-unlock/ci/all-tests.ps1` | **448 of 448** (seven tests need 90–441 s) | grouped ctest run |
| the ledger counts launches, not queries | re-measured coverage | MoE totals halve; every other route reproduces | corrected table above |

**Not verified, and named rather than implied:** functional agentic quality (needs an isolated code
executor), a goodness-of-fit test of the sampling distributions (needs hundreds of samples), Linux and
CUDA 12.9, a stock card, tensor parallelism, 24-hour endurance and energy per token.

## Measurement protocol

This session produced five claims that later had to be withdrawn, every one of them from a measurement
taken under a condition nobody checked. What follows is the protocol those failures taught, and every
number below was taken under it or is marked otherwise.

1. **One server at a time.** A second engine on the card, even a dying one, changes the result by up to
   fifty times. Confirm with `nvidia-smi` that the card shows under 3 GiB in use before each run, and
   never start a run while a previous server is still exiting.
2. **Watch the power draw.** A healthy prefill pulls 350–420 W at 2,500–2,700 MHz and 100% SM
   utilisation; the pathological state shows 100% utilisation at **140 W**, where a 204,000-token
   prompt stops completing. A run in that state is not a slow result, it is no result.
3. **Paired and order-balanced.** Alternate which arm runs first between pairs; drift is real
   (16,384-token pairs vary ±1%, 131,000-token pairs ±6%, and a degraded arm once read 4,817 against
   8,527 tok/s).
4. **Six pairs, and a base range.** Report the median of the paired deltas, how many pairs are
   positive, and the base arm's full range, so a reader can see whether the machine cooperated.
5. **Timers, not totals, for attribution.** Draft counts cannot separate two widths whose round counts
   differ by one (7×6 = 6×7), and a switch that never executes can still gate a fast path — only a
   removal experiment answers that.
6. **Say what was not measured.** The 204,000-token configuration is not measurable on this card; the
   probe with a single unlabelled card refuses to classify; Linux, a stock card, tensor parallelism,
   endurance and energy have no data here at all.

## Provenance

Unlike the December 6–7 runs, this build is self-consistent: both executables were compiled and
linked from this checkout at `742f3a54a` with nothing borrowed from another build tree.

| Item | Value |
|---|---|
| Version string | `ninfer 2026-11-27.2+rtx4090-v0.1.18-16-g742f3a54a (nvcc 13.4.92, 89)` |
| Configure | Release, `CMAKE_CUDA_ARCHITECTURES=89`, `CMAKE_CUDA_FLAGS=-lineinfo`, tests and benchmarks on |
| `ninfer-serve.exe` | SHA-256 `E8E86E1E61299BD3B43AE70BA97E65A2E1066D62F0EF907C62592646086C4A38` |
| Artifact | `Qwen4-Heretic-UD-IQ4_XS-v2-denseonly-Vision-MTP-DFlash2-Q8_0.ninfer`, SHA-256 `896FB33B…D6AC8` |
| Table | `Qwen4-35B-A3B-ngram-table-IQ4_NL-ninfer-v3.ninfer`, SHA-256 `3E80FF27…C7C24` |
| Server flags | `--max-context 204800 --kv-dtype int8 --kv-resident 32768 --expert-residency device --ngram-residency ram --host-cache-mib 8192 --device-profile auto --spec dflash2 --draft-tokens 6 --draft-min-p 0.6 --cuda-graph --max-concurrency 1` |

The Q8_0 table the earlier reports pinned is not on this host, and the artifact's own declared
IQ4_NL table (`cd720cc0…`) is absent too; every number here therefore uses the IQ4_NL table above
as the fixed table of both arms. Requests: a synthetic Python fixture tokenized to exactly 8,192
prompt tokens, 32 generated tokens, temperature 0, seed 123, `ignore_eos`, `cache_prompt=false`;
plus one 6-token warm request whose templated prompt is 19 tokens.

## Method

`src/ops/common/dispatch_ledger.h` records each selector decision where it is taken: the dense and
MoE MMQ tile choice with its format and geometry, `try_projection`'s decline reason, the sparse
kernel variant with page shift and split, the hyper-connection read variant, and the fixed-point
reduction variant. It costs one cached boolean test per decision when off, allocates nothing and
issues no CUDA call; `bench/ops/sm89_dispatch_ledger.py` decodes the CSV.

One run per arm. Arms: `base` = all eight switches `0`; `all` = all eight `1`, both set explicitly
per process. The ledger counts decisions per launch, so a captured CUDA graph counts once per
capture; per-replay multiplicity is not visible here. The MoE selector's counts include its
workspace "does this tile fit" queries (one pair, no copy width), which take no kernel; the
route and geometry columns are unaffected, but the call totals are upper bounds on launches.

## Coverage by prefill chunk

Hits are launches of the experimental kernel in one 8,192-token request plus the 19-token warm one.
`0` means the switch was enabled and its predicate never matched a real call.

| Switch | chunk 1024 | chunk 2048 | chunk 4096 | Failing term |
|---|---|---|---|---|
| `UNLOCK_LT` | 0 of 648 calls | 5 hits of 360 | 3 hits of 216 | `n∈{2048,4096}` and the m==1024 ⇒ n=k=4096 clause; the only eligible shape is the BF16 (m,2048,2048) projection |
| `MMQ_TUNE` | 0 of 1,436 | 0 of 869 | 0 of 591 | the table names (rows 2048,k 512) and (rows 1024,k 2048); production is rows 256…8192 with k 2048/4096/10240 |
| `MOE_TUNE` | 0 of 4,704 (2,352 after the launch fix) | 394 gate/up of 2,832 | 0 of 1,896 | routed gate/up columns must be 16 or 64; down (q4_k) has no key; the shared expert runs one pair per token |
| `FIXED_TUNE` | 706 of 784 | 197 shared of 472 | 0 of 316 | routed needs T∈{128,512,1024}, shared needs T∈{512,1024,2048}; at T=4096 neither matches |
| `SPARSE_TUNE` | 83 at T=1024 | 47 at T=2048 | 29 at T=4096 | T must be 128/1024/2048 (or 4096 at shift 6) with 2 KV heads, unsplit, 8 query heads per KV head |
| `SPARSE_STREAM_TUNE` | 0 | 0 | 0 | every shift-2 call is a decode or verification of 1–7 tokens; the switch's list starts at 128 |
| `HC_TUNE` | 713 at T=1024 | 0 | 0 | T∈{512,1024,2048} |
| `HC_FUSE` | 0 | 397 at T=2048 | 239 at T=4096 | T∈{512,2048,4096}; T=1024 is excluded |

The decisive observation is that **the executed route set is disjoint across chunk widths**. No
chunk width executes all five "exact" routes; `MMQ_TUNE` and `SPARSE_STREAM_TUNE` execute nothing
at any width. A profile comparison that changes chunk size therefore compares different kernel
sets, not the same profile at a different width.

Sparse-attention page layout for this configuration: `stream_width = max(verify_width,1) = 7` and
`stream_slots = 8,192`, so a call of at most 7 tokens reads the four-position pool (shift 2) and a
prompt chunk reads the staged 64-position pages (shift 6). Measured launches: shift 2 with a split
(still one of at most eight queries spreading positions over CTAs) at T=1…7 for every verification
round
whatever the chunk width, and shift 6 unsplit at the chunk width. Both shift-2 and shift-6 rows
appeared in every arm, so streaming is active at 204,800 positions with 32,768 resident.

## Output identity

Across every arm and chunk width of this report the 32 generated tokens are byte-identical
(SHA-256 of the response text prefix `079E1DB917D9`), including `all` against `base`. Greedy
equality over 32 tokens is a smoke check, not a quality qualification: it does not cover long
contexts, sampling, tool calls, or the routes that do not execute here.

## Repeated pair at chunk 4096

Four order-balanced rounds (`AB1`, `BA1`, `AB2`, `BA2`) of `base` against `all`, same artifact,
table, flags and requests as above, 16,384 and 204,000-token prompts in every round, 128 generated
tokens. Paired within a round, so each pair ran back to back on one host.

| Prompt | `base` prefill median (range) | `all` prefill median (range) | Paired `all`−`base` | Decode median | Drafts | Text |
|---:|---:|---:|---|---:|---|---|
| 16,384 | 8,723.5 (8,682.5–8,770.4) | 9,079.8 (9,054.4–9,112.2) | +3.92, +3.98, +4.49, +3.90, +3.85, +4.24%; median **+3.95%** | 354.8 / 354.0 | 91/210 both | identical |
| 204,000 | 7,596.8 (7,592.3–7,637.9) | 7,862.7 (7,842.9–7,867.4) | +2.96, +3.25, +3.54, +3.55%; median **+3.40%** | 381.9 / 381.7 | 100/162 both | identical |

The 16,384-token cell started as four pairs whose deltas spanned +3.25% to +7.50% depending on
which arm ran first; six pairs in an interleaved ABBA order (three each way) collapsed that to
+3.85…+4.49% with median +3.95%, so the earlier spread was position, not effect. The 204,000-token
cell was tight from the start. Decode rate, draft counts and generated text are unchanged in both
cells, consistent with the coverage tables: at chunk 4096 the changed routes are all prefill-side.

## Which route produces the 204,000-token gain

Single-switch arms, two order-reversed rounds each, 204,000-token prompt, chunk 4096.

| Arm (switches on) | Prefill median tok/s | vs `base` |
|---|---:|---:|
| `base` (none) | 7,561.1 | — |
| `lt` (`UNLOCK_LT`) | 7,582.3 | +0.28% |
| `sparse` (`SPARSE_TUNE`+`SPARSE_STREAM_TUNE`; only shift-6 T=4096 fires) | 7,651.0 | +1.19% |
| `hc` (`HC_TUNE`+`HC_FUSE`; only `HC_FUSE` fires at T=4096) | 7,785.5 | +2.97% |
| `exact` (the five) | 7,833.5 | +3.60% (paired +3.55%, +3.65%) |

The fused hyper-connection norm+inject epilogue carries about 82% of the total; the tuned sparse
kernel adds about a point; `UNLOCK_LT`'s three calls are inside noise. The parts do **not** add:
2.97 + 1.19 + 0.28 = 4.44% exceeds the measured 3.60%, so the routes overlap in the same
memory-bound phase and must be judged as a group.

## Single-run timings (indicative only)

| Chunk | Arm | Prefill tok/s | Decode tok/s | Draft accepted |
|---:|---|---:|---:|---|
| 1024 | base | 7,146.5 | 445.6 | 25/30 |
| 1024 | all | 7,148.7 | 440.8 | 25/30 |
| 2048 | all | 7,743.7 | 453.8 | 25/30 |
| 4096 | base | 8,850.8 | 375.6 | 24/36 |
| 4096 | all | 8,453.3 | 384.5 | 24/36 |

One sample per cell, no order randomisation, 8,192-token prompts, uncontrolled temperatures. The
chunk-4096 difference (−4.5% prefill for `all`) is the size and direction of the published
16,384-token loss and is worth a repeated pair; none of these numbers is a decision.

## Dispositions

* **`NINFER_SM89_MMQ_TUNE` and `NINFER_SM89_SPARSE_STREAM_TUNE` have zero production coverage**
  for this artifact at every chunk width tested. The roadmap allows retiring a non-hitting rule from
  the candidate profile; these two are retired as profile members until a route that matches them
  exists (a 2043-token shift-2 call appears only in the isolated codec bench).
* **`NINFER_SM89_UNLOCK_LT` executes 3–5 calls per request**, all one BF16 (m,2048,2048)
  projection. Its history of ±1–3% model deltas cannot be attributed to this volume; measure it as
  a regression risk, not an optimization.
* `FIXED_TUNE`, `HC_TUNE`, `HC_FUSE` and `SPARSE_TUNE` do execute, but never all four together:
  chunk 1024 runs the fixed-point and grouped-inject routes, chunk 2048 the MoE tile, fused
  inject and shared fixed-point routes, chunk 4096 the fused inject and sparse tuned routes.

## Cached and incremental turns (the agentic workload)

Same flags and artifact, chunk 4096, one 200,000-token history per arm. Three requests with
`cache_prompt=true`: a cold 200,000-token prompt, an append of 64 tokens, and a divergent edit
placed 32 tokens before the end. Two order-reversed rounds per arm; `prompt_ms` from the response.

| Request | cached / computed | `base` | `hc` | `sparse` | `all` |
|---|---|---:|---:|---:|---:|
| cold 200,000 | 0 / 200,000 | 26,530.1, 26,517.0 (L) | 25,757.2, 25,896.1 | 26,252.3, 26,354.6 | 25,637.9, 25,665.4, 25,664.9 (L) |
| append 64 | 200,007 / 57 | 131.4, 131.2 (L) | 131.2, 131.9 | 130.8, 130.0 | 129.3, 129.4, 130.2 (L) |
| diverging edit | 199,424 / 659 | 921.6, 861.9 (L) | 860.6, 871.8 | 852.4, 856.1 | 855.8, 854.9, 833.8 (L) |

Milliseconds; every append and divergent turn reused 200,007 or 199,424 tokens, so the computed
suffix is 57 or 659 tokens in every arm. `(L)` marks the two runs captured with the ledger on.

* **Cold**: `all` and `hc` are 2.5–3.4% faster, reproducing the paired 204,000-token result.
* **Append**: about 130 ms in every arm; the spread between arms (±1.5%) is the size of the
  difference, and no tuned route matches a 57-token call.
* **Diverging edit**: `base` alone varied by 7% between its two runs (921.6 and 861.9), so the
  0.8–9.5% span against `all` is not attributable to the switches — and the ledger shows why: the
  incremental turn's recomputed span is 2,816 tokens (and 2,048 in another case), which appears in
  `hyper_connection` only as `plain`, never `fused_norm_inject`.

**Structural finding.** Every one of the five executing switches gates on an exact token count
(128/512/1024/2048/4096 and, for the sparked sparse kernel, 4096 at shift 6). A cached turn
recomputes an arbitrary remainder — here 57, 659, 2,816 or 2,048 tokens — so the profile is inert
on the cached and incremental path, which is the one the primary "time to a solved task" metric
depends on. The measured prefill gains therefore come from cold long prompts only, and adding
further exact-token gates would not change that. The next optimization for this workload has to be
shape-adaptive (a measured band that covers arbitrary widths) or target the incremental path's own
cost (KV restaging, restore, partial-chunk replay).

## Where the incremental turn's time goes: KV restaging

The ledger now also counts the streamed layers' historical-prefix restage (`stage()`, route
`kv_stage`) and which read path attention took (route `kv_read`). One run of the cached scenario
above, chunk 4096, 32,768 resident positions, INT8 KV, `base` arm:

| History | cold prompt_ms | append prompt_ms (57 computed) | diverge prompt_ms (595–659 computed) | restaged in the run |
|---:|---:|---:|---:|---:|
| 200,000 | 26,586.7 | 130.9 | 983.7 | 47,682 MiB |
| 32,768 | 3,929.7 | 57.4 | 228.8 | 780 MiB |

The append turn restages 10 layers × 2 planes × 100,032 KiB ≈ 1.95 GiB plus 61 MiB of scale
planes; the ledger rows are keyed by first position, so the append (`first=200,007`) and the
diverging edit (`first=199,424`) are attributable individually. Dropping the history 6.1× drops
the append turn by 73.5 ms, which values the copy at ~22 GB/s of effective PCIe bandwidth and
identifies it as the dominant term of an incremental turn.

Why it cannot simply be skipped: the device staging copy is **one buffer shared by every streamed
layer** (`RankState::kv_staging`), so each layer copies its prefix from the authoritative host
copy on every wide call — the per-layer reuse guard (`kv_staged_end >= first`) only helps
consecutive chunks of the same layer. A per-layer staging copy would fix it and costs 10 × 200 MiB
= 2 GiB of device memory, which the 204,800-position configuration does not have (237 MiB free).
The narrow pooled path cannot take these calls either: `kv_stream_resolve` needs
`tokens × 513` slots and the pool has 8,192, so it serves at most 15 queries, and every
incremental suffix here is wider than that.

Which calls pool and which restage follows `stream_width = max(verify_width, 1)`. With MTP
(`--spec mtp --draft-tokens 14`, proposals capped at 9) the verification is 11 tokens and the ledger
shows `kv_read path=pooled tokens=11` — MTP verification therefore does **not** restage, and the
pool handles 11 queries correctly over a 200,000-token history. With DFlash2 (`--draft-tokens 6`)
verification is at most 7 tokens, also pooled, but its 57-token append is staged and pays the whole
prefix copy. The same arithmetic applies to DFlash2 at more than one sequence: the pool has 8,192
slots, which covers 15 queries at the 513-block worst case, while `stream_width` is the per-sequence
verification width, so a two-sequence verification of 14 tokens is staged although it would fit the
pool. That cell was not measured (the harness here runs one sequence).

So the measured target for roadmap 3.2 is concrete: ~2 GiB per incremental turn, ~22 GB/s, ~73 ms
at 200K, and the fix is a union-resolve that copies the distinct blocks a call selects instead of
its whole prefix, falling back to contiguous staging when the union does not fit the pool. That is
a KV-contract change (compaction table, capture-safe sizing, fallback) and was not attempted in
this pass.

## Selective staging of the pages a call reads (roadmap 3.2)

The staged path used to copy a streamed layer's whole prefix from the host copy into one device
staging buffer shared by every layer, on every wide call. The attention reads only the positions
its indexer selected plus each query's own incomplete page, so the copy now takes exactly those
pages: `kv_stream_stage_selected` marks the union on the device (one block per query, so a prompt
chunk's grid depends only on its token count), then copies each marked 64-position page of every
plane in 16-byte vectors. The staging view keeps the identity block table, so no consumer changes;
unmarked pages keep stale bytes that no kernel reads. The part's own positions come from the host
copy, which already holds them, so the second append into staging disappears on this path.

Opt-in with `NINFER_KV_SELECTIVE_STAGE=1`; the contiguous copy stays the default and the fallback.
The op has its own case in `tests/ops/test_kv_stream.cpp`: three selected positions and a query's
own page are staged from the host copy across all four INT8 planes, and every other page keeps its
sentinel.

**First measurement was wrong, and the correction matters.** The first version of the mark kernel
shifted a selected entry by the page shift, treating the indexer's output as positions. It holds
four-position **block indices** (`select_row` writes `out[b] = b` over blocks in
`src/ops/qsa_indexer/qsa_indexer.cu:580-592`), so a 64-position page is `block >> (6 − 2)`, and the
kernel marked a quarter of the pages it had to. The op test agreed with the wrong assumption, so it
passed; the defect surfaced only when a profile arm combined the switch with the tuned sparse
kernel and produced a different response hash. Isolating the factors — `base`+selective, and
`winner`+contiguous — showed the switches were innocent and the staging was not.

Re-measured after the fix (two runs per arm, text hashes identical inside every case):

| History 200,000, chunk 4096, INT8 KV | case | contiguous | selective | change |
|---|---|---:|---:|---:|
| DFlash2 K6 | cold 200,000 | 26,551.0, 26,653.6 ms | 26,998.0, 27,063.3 ms | **+1.7% slower** |
| DFlash2 K6 | append 64 (57 computed) | 130.3, 131.0 ms | 97.2, 99.6 ms | **−25%** |
| DFlash2 K6 | diverging edit (659 computed) | 938.1, 867.3 ms | 837.3, 840.7 ms | −5.5% |

The earlier table in this report — −3.5% cold, −47% append, −16% diverging, −4.3/−49/−13% with MTP,
and the BF16 pair — was measured with the under-marking kernel. Those numbers are **withdrawn**:
they describe a computation that read stale KV pages, and the text identity they reported came from
a fixture whose 8–32 token continuations did not flip. Only the numbers in the table above, taken
after the fix with matching response hashes, describe this change.

A width sweep with `NINFER_KV_SELECTIVE_STAGE_MAX_TOKENS` (the gate is 1,024 by default) puts the
boundary in perspective:

| case (200,000-token history, INT8, chunk 4096) | contiguous | selective, ≤1,024 | selective, ≤4,096 |
|---|---|---:|---:|
| cold 200,000 | 26,551.0, 26,653.6 ms | 26,512.1, 26,998.0, 27,063.3, 26,676.0 ms | 26,671.5, 26,825.0 ms |
| append 64 (57 computed) | 130.3, 131.0 ms | **98.5, 97.2, 97.2 ms** | **97.4, 96.6 ms** |
| diverging edit (2,816-token spans) | 938.1, 867.3 ms | 961.9, 824.9 ms | 821.2, 849.5 ms |

Only the append cell separates: every selective run is about 97 ms against 130–131 ms for every
contiguous one, a non-overlapping 25%. The cold and diverging cells span 820–962 ms and
26,512–27,063 ms with the arms interleaved, so neither a loss nor a gain is demonstrable there at
two to four runs per arm; the "+1.7% cold" and "−5% on 2,816-token spans" claimed in the previous
revision of this section were run-to-run spread, not the gate. The gate stays at 1,024 because it
confines the change to the one cell that shows an effect and leaves wide prompts on the path the
rest of the engine was measured with.

The BF16 pair from the withdrawn table is re-run after the fix and is reported separately below.
Not yet covered: FP16, the rotated and NVFP4 caches (the op test covers all six storages), Vision,
a restored image, pool exhaustion, and `--tensor-parallel`.

**Side observation.** A BF16-KV cold prefill of 200,000 tokens at chunk 4096 ran at 819.6 tok/s in
the throughput line before it was abandoned, against roughly 7,500 tok/s for INT8 at the same
geometry. One observation under a partially completed request, so it is a pointer for the KV-format
work rather than a measurement, but the direction is large enough to matter for anyone choosing
`--kv-dtype bf16` at long context.

### BF16 cache, after the fix

Same harness, 32,768-token history, chunk 1024, BF16 KV, one run per arm on the fixed build:

| case | contiguous | selective | change |
|---|---:|---:|---:|
| cold 32,768 | 4,366.1 ms | 4,390.5 ms | +0.6% |
| append 64 (57 computed) | 69.7 ms | 70.9 ms | +1.7% |
| diverging edit (595 computed) | 304.2 ms | 301.5 ms | −0.9% |

Response hashes match inside each case. There is no gain here, which fits the mechanism: a
32,768-token prefix at chunk 1024 is only 512 pages, so the union is nearly the whole prefix and the
copy has nothing to skip. The pre-fix BF16 numbers in the withdrawn table (−24%/−12%) came from the
under-marking kernel and are not evidence for this change. BF16 is therefore *unchanged* at this
cell rather than qualified at 200,000 tokens, where the prefix is large enough for the union to pay.

## The fused hyper-connection gate at the default chunk width

`HC_FUSE` listed 512/2048/4096 tokens; 1024, the default prefill chunk, was excluded after an early
"T1024 no-write 0.880×" screen. That screen measured the variant without an injection write, while
the gate also requires `has_inject`, so the two do not describe the same work. Adding 1024 to the
gate (opt-in as before) and running four order-balanced pairs at chunk 1024:

| Prompt | `base` prefill median | `hc` (fused at T=1024) | Paired `hc`−`base` | Decode | Drafts | Text |
|---:|---:|---:|---|---:|---|---|
| 16,384 | 7,094.6 | 7,186.2 | +2.44, +0.20, +0.64, +1.86%; median **+1.25%** | 472.3 / 474.9 | 104/138 both | identical |
| 204,000 | 5,608.6 | 5,622.0 | +0.39, +0.18, +0.29, +0.53%; median **+0.34%** | 420.6 / 419.5 | 104/138 both | identical |

All eight pairs are positive, but the effect at 16,384 tokens spans +0.20…+2.44%, so a ~1% median is
the honest reading. Teacher-forced logprobs after a 159,088-token prefix at chunk 1024 are
bit-identical between the arms, so the width does not change the arithmetic.

## Long-position numerics: teacher-forced logprobs

The llama.cpp completion endpoint refuses `n_probs`, so token logprobs come from the OpenAI chat
endpoint (`logprobs: true, top_logprobs: 5`) with the same fixture text as one user turn.
`bench/ops/sm89_logprob_delta.py` compares two arms position by position.

| Prefix (templated) | Arm A | Arm B | Positions | max abs Δ logprob | top-5 set differences |
|---:|---|---|---:|---:|---:|
| 164,358 | `base` | `all` | 32 | 0.000e+00 | 0 |
| 198,918 | `base` | `all` | 32 | 0.000e+00 | 0 |

Every teacher-forced token logprob is **bit-identical** between the baseline and the arm with all
eight switches on, at both long prefixes, and the top-5 candidate sets match exactly. The routes
that execute at chunk 4096 (fused hyper-connection norm/inject, the tuned sparse kernel at T=4096,
and the three eligible `UNLOCK_LT` projections) therefore reproduce the baseline arithmetic at
198,918 positions rather than merely staying inside a tolerance. That is stronger than the roadmap's
quality gate asks for this class of change, but it covers only these routes at these shapes: the two
zero-coverage switches cannot be judged by it, and no corpus perplexity, sampling distribution,
tool-call or agentic-task quality was measured.

## Cache turns: append, divergent edit, displacement and return

Two runs per arm at a 200,000-token history (the sequence cache is reused, `cache_prompt=true`),
INT8 KV, chunk 4096, DFlash2 K6, text hashes identical inside every case:

| case | cached / computed | contiguous | selective | change |
|---|---|---:|---:|---:|
| cold 200,000 | 0 / 200,000 | 26,526.1, 26,578.8 ms | 26,539.0, 26,644.5 ms | ≈0 |
| append 64 | 200,007 / 57 | 131.2, 132.0 ms | 98.5, 97.7 ms | **−25%** |
| diverging edit | 199,424 / 659 | 850.9, 859.3 ms | 830.0, 835.5 ms | −3% |
| unrelated 2,723-token prompt | 0 / 2,723 | 911.1, 922.6 ms | 907.7, 909.5 ms | −1% |
| return to the original history | 199,936 / 64 | 250.7, 253.7 ms | 225.7, 221.9 ms | **−11.6%** |
| the same with a 98,450-token displacement (one run per arm) | 199,936 / 64 | 518.1 ms | 484.0 ms | −6.6% |

**The state store, not the prefill, is the incremental turn's cost.** The engine's
`state_transfers.*.seconds` fields were always zero because `store_image` and `restore_stored` in
`qwen4_exp_core.cpp` counted bytes without timing them. Timing both around `store.put` and
`store.load` makes the field a measurement:

| request (200,000-token history, INT8, chunk 4096) | prefill | TTFT | total | reuse path | reused | TTFT − prefill |
|---|---:|---:|---:|---|---:|---:|
| cold 200,000 | 26.639 s | 26.641 s | 26.669 s | `root` | 0 | 0.002 s |
| append 64 | 0.131 s | 0.136 s | 0.165 s | `private_endpoint` | 200,007 | 0.005 s |
| diverging edit | 0.620 s | 0.951 s | 0.976 s | `private_long_anchor` | 199,424 | **0.331 s** |
| unrelated 98,450-token prompt | 12.162 s | 12.893 s | 12.918 s | `root` | 0 | 0.731 s |
| return to the original history | 0.123 s | 0.589 s | 0.616 s | `private_long_anchor` | 199,936 | **0.466 s** |

With the fields filled, the intervals report **4 stores / 0.870 s / 9.10 GB** and
**2 stores / 0.729 s / 4.55 GB**, and one load / 0.096 s / 2.27 GB. Divided by their counts, **one
image is 2.27 GB and one store costs 0.22 s** (10.4 GB/s), against 0.096 s to load it back
(24 GB/s). That size is exactly what the design predicts: 200,000 positions × 10 sparse-attention
layers × (512 B of K + 512 B of V) = 2.05 GB, plus the indexer's pooled keys (128 × 4 × 50,000 per
layer ≈ 0.26 GB). **The image holds the session's KV and nothing redundant.**

So the cost is not payload but **frequency**: this five-request scenario stored four images, one per
turn, and the gaps in the table are those stores — the diverging edit pays 0.33 s and the return
0.47 s of TTFT over its prefill, while the 57-token append pays 5 ms because no store runs on it.
The incremental turn is therefore dominated by ~0.22 s of image writing per turn, which is forty
times the 5 ms a cached append spends on prefill and twice its 0.12 s of token work.

**Pinning readiness decides a quarter of that.** The store pins its pages from an idle worker, so
back-to-back turns never wait for it. Two runs per pacing at a 200,000-token history:

| pacing between the five requests | stores | state d2h seconds | bytes | per store |
|---|---:|---:|---:|---:|
| none (back to back) | 6, 6 | 1.346, 1.388 s | 13.65 GB | **224.3, 231.3 ms** |
| 5 s idle before each turn | 7, 7 | 1.170, 1.172 s | 14.80 GB | **167.2, 167.4 ms** |

The same image is written 27% faster once the pages are already pinned, from 9.9 GB/s to 12.7 GB/s,
and the requests' TTFT−prefill gaps follow (the fourth and fifth requests fall from 0.59/0.41 s to
0.27/0.20 s). The code shows why: `take_pages` pins on demand when the free pinned pages fall
short, so a back-to-back turn pays the pinning of a fresh 2.3 GB chunk (~57 ms) inside its store,
while an idle-worker `pin_ahead` has already paid it.

**The store also duplicates the streamed layers' KV.** An image region is "device memory, or a
streamed layer's host copy" (`executor.cpp`, `ImageRegion`), and with `--kv-resident 32768` every
sparse layer's authoritative KV already lives in host memory. About 2.05 GB of the 2.27 GB image is
therefore copied *from host to host* into the store's pages, at the 13.6 GB/s the store shows — the
rate a host-side copy gets, not the 24 GB/s the load path reaches from pinned memory. Making the
image reference the sequence's immutable host pages, with copy-on-write for the last partial page,
would remove roughly 2 GB of copying per turn; that is exactly the sibling-image page sharing
roadmap 8.1 asks to evaluate against WaveCut #674/#677, and it is a page-ownership change, not a
tuning knob.

A supporting A/B — the same store with the sparse layers device-resident, where the copy becomes
device→host — did not run: this harness's 98,450-token displacement prompt exceeds a 32,768-position
context, and the case list has no small-displacement variant. The duplication claim therefore rests
on the region source in the code and on the measured copy rate, not on a completed pair.

An earlier revision of this section said "9 GB, four times the nominal KV"; that divided a
four-store interval by one store and is corrected here. The preceding statement that the counters
were "not instrumented" is likewise superseded by the timing above.

**The answer, from the telemetry that was already being collected.** Every interval event carries the
context cache's counters, so the question did not need a new probe. Over a whole cached-turn run —
seven intervals including a 98,450-token displacement and the return — the totals are:

| counter | value |
|---|---:|
| `state_transfers.d2h.count` | **6** (six image stores, matching the measured store count) |
| `state_transfers.h2d.count` | 1 |
| `state_operations.restores` | **0** |
| `state_operations.forks` / `moves` | 0 / 0 |

So images are **stored six times and restored never**: the store path is write-only in this workload,
returns resolve the sequence's own host KV, and roadmap 8.1's host-page sharing would optimise a path
this traffic does not take. The valuable change here was the opposite one — not storing, which is what
the store-gain policy does (five of six stores skipped, 1.4 s of a five-turn scenario).

A second, self-tuning form of the same change now exists: `NINFER_KV_STORE_GUARD=1` stops storing
once a process has written eight images and restored none, and any restore anywhere turns it back on.
On the cached-turn scenario, two runs an arm:

| arm | return after a 98,450-token displacement | cache hits |
|---|---:|---|
| guard off | 590.3, 636.9 ms | 199,936 in both |
| **guard on** | **512.3, 521.4 ms** | 199,936 in both |

So the guard takes 15% off the return with identical reuse — it removes the competition between a
write and the request that follows it. Sweeping the threshold (`NINFER_KV_STORE_GUARD_WRITES`, one run
each) puts the default in the good region, and shows that guarding *earlier* is worse:

| writes before the guard stops | return after the displacement |
|---:|---:|
| 2 | 589.2 ms |
| 4 | 575.9 ms |
| **8 (default)** | 512.3, 521.4 ms |
| 16 | 519.7 ms |

Eight and sixteen are equivalent within the spread, two and four are 12% worse — a lower threshold
blocks a write the return then has to pay for some other way, even though the reported hit is the same
199,936 tokens. It stays opt-in: it is only correct for a workload that writes
more than it reads, which is what the eight-writes-no-restore condition detects, and the token-gain
policy above is the direct control.

**A correction on how the restore question was read.** This section earlier argued from a
`materialization` counter that stayed zero that returns reuse the sequence's own host KV rather than
a stored image. That counter belongs to the Engine's *admission* materialization
(`MaterializingRequest` in `engine_core.h`) and never described the context image at all, so it
settles nothing. The image-restore telemetry is `state_h2d_count` / `state_h2d_bytes` /
`state_h2d_seconds`, fed by `observe_transfer` in `context_cache/resource_manager.h`, and it was
not read in that experiment. What is measured is the cost: a return after a 98,450-token displacement
takes 484–518 ms, and the store and load paths cost 167 ms and 96 ms for a 2.27 GB image.

Roadmap 8.1's image store/restore path is therefore **not exercised by this harness**: its triggers
(multiple concurrent anchors, eviction under pressure, compaction) need a different workload, and
the −11.6%/−6.6% here are host-KV re-resolution numbers.

## Store policy: skip images that add little (opt-in)

Since an image costs ~0.2 s to write and a turn's state usually extends the previous one by a few
hundred tokens, `store_image` now compares the new prefix against the best image already stored and
skips the store when the gain is below `NINFER_KV_MIN_STORE_GAIN` tokens (0, the default, stores
every turn as before). The comparison only applies to media-free images whose tokens are a prefix.

Five-request scenario at a 200,000-token history, two runs per setting:

| setting | stores | store seconds | TTFT−prefill (req 3/4/5) | diverging edit | return |
|---|---:|---:|---|---:|---:|
| gain 0 | 6, 6 | 1.563, 1.370 s | 0.32/0.72/0.46 and 0.31/0.58/0.41 s | 878.4 ms | 583.7, 530.0 ms |
| gain 1024 | **1, 1** | **0.264, 0.260 s** | **0.10/0.001/0.11 and 0.10/0.001/0.10 s** | **403.7 ms** | **282.5, 282.0 ms** |

Every response is byte-identical between the settings, and the only behavioural difference is the
return recomputing 576 tokens instead of 64 — it now hits the 199,424-token image rather than the
199,936-token one — which is still 0.28 s against 0.53–0.58 s. On this trace one image (the cold
anchor) served every later turn, so five of the six stores were nearly pure waste: **1.1 s of store
time removed from a five-turn scenario**.

On the bounded agentic suite (six tasks, 146,315-token first prompt, two rounds per setting) the same
policy gives 34.78 s against 34.12 s, **−1.9%**, with 6/6 submitted and 30 tool calls in both. The
effect is smaller there because each task's turns are shorter and its stores cheaper in proportion.

A twenty-turn append loop (200,000-token history, +64 tokens a turn) shows **no difference**: both
settings compute 57 tokens per turn and take 130 ms of prefill, 2.60 s of prompt time over the loop
for `gain 0` and 2.61 s for `gain 1024`. In a continuous session one live slot serves every turn,
so no image lookup and no per-turn store is on the turn's path at all. The policy's benefit is
therefore confined to traffic that **displaces or branches** — exactly the diverging edit and the
return above — and it costs nothing in a steady loop.

The default stays 0. What it would take to change: a multi-turn trace with media, concurrent
sessions, and restore-heavy behaviour, since a policy that stores fewer images trades store cost for
recomputation and this evidence covers text turns on one artifact.

## Task-level effect: a bounded agentic suite

`bench/ops/sm89_agentic_eval.py` drives six repository-fix tasks through the OpenAI tool-call API
against a mock repository: the model must read `issue.md` and `implementation.py`, write a full
implementation, check syntax and submit. Nothing is executed and hidden tests are unavailable, so
the harness scores **submitted** (reads both files, writes, syntax and entry point parse) rather
than functional correctness. `bench/ops/sm89_agentic_tasks.json` is a local six-task fixture added
for this line; it is not the historical twelve-task suite and not HumanEval or MBPP.

Two order-reversed rounds per arm, chunk 4096, DFlash2 K6; `winner` = FIXED+SPARSE+HC_TUNE+HC_FUSE
with `NINFER_KV_SELECTIVE_STAGE=1`.

| Repository context | Arm | Submitted | Total wall | Median task | Cold prefill | Cached turn | Decode |
|---|---|---:|---:|---:|---:|---:|---:|
| 4,000 lines, 146,315-token first prompt | `base` | 12/12 | 69.81 s | 2.91 s | 7,787.0 tok/s | 165.3 ms | 213.1 tok/s |
| 4,000 lines, 146,315-token first prompt | `winner` | 12/12 | **65.50 s** | **2.66 s** | **8,025.0 tok/s** | **84.8 ms** | 211.6 tok/s |
| 600 lines, 22,600-token first prompt | `base` | 12/12 | 29.74 s | 1.48 s | 8,263.2 tok/s | 70.0 ms | 252.0 tok/s |
| 600 lines, 22,600-token first prompt | `winner` | 12/12 | 29.48 s | 1.48 s | 8,513.3 tok/s | 69.4 ms | 250.9 tok/s |

Paired over the two rounds at the long context, every task improved: binary-search −9.0%,
dedupe-stable −11.2%, merge-intervals −6.2%, moving-average −4.2%, parse-csv-line −6.1%,
retry-delays −11.5%, **total −5.8%**. At the short context the same comparison is −1.0% with two
tasks slightly slower, i.e. nothing. Tool-call counts are identical in every task (five calls), so
the difference is time, not behaviour.

The decomposition is the useful part. Both arms serve 95.8% of this session's 297,010 prompt tokens
from the prefix cache, cold prefill rises 3.1%, decode is unchanged (213.1 against 211.6 tok/s, the
same 3,968 accepted drafts of 9,876 proposed), and the **cached turn itself halves: 165.3 → 84.8 ms**
— which is the selective staging removing the whole-prefix restage on each appended turn. At a
22,600-token context the cached turn is already 70 ms and the profile barely moves it (−0.9%), which
is what a prefix-sized copy would predict.

That is the expected shape: the profile changes prefill-phase routes, so it shortens a turn whose
prompt is 30K tokens and does nothing measurable when the whole repository fits in a few thousand.
It is a *time-to-submit* measurement with syntax-only scoring — it says nothing about whether the
implementations are correct, which needs a functional harness that executes candidate code in an
isolated worker.

## Read-only throughput probe (roadmap 1.1)

`ninfer-calibrate --probe` now rates the arithmetic regime with dense, register-resident warp MMA:
eight independent accumulator chains per warp, 12 blocks per SM (the SM's whole 1,536-thread warp
budget), four modes, every output checked against its closed form before any timing, and each mode
sampled over nine independent intervals of eight launches.

```
throughput probe | NVIDIA GeForce RTX 4090 | SMs 128 | max clock 2535 MHz
  bf16xf32: 286.103 TFLOP/s, median 2.88229 ms, spread 12.6369%, outputs exact
  fp16xf32: 309.79 TFLOP/s, median 2.66191 ms, spread 6.21675%, outputs exact
  fp16xf16: 303.66 TFLOP/s, median 0.678912 ms, spread 14.0819%, outputs exact
  s8xs32: 607.32 TOP/s, median 2.71565 ms, spread 8.602%, outputs exact
  ratio bf16/s8: 0.520246, spread 12.3278%
  ratio fp16/s8: 0.515996, spread 10.6059%
  verdict: indeterminate (no labelled reference bands: a stock card must stay on the stock plan)
```

The **paired ratios** are the quantity to fit a band on: each sample times the affected and the
control half back to back (four launches each, order alternating between samples), so whatever clock
the card sits at cancels. Both land on 0.52 against the 0.50 the instruction shapes predict — an
affected/control pair behaves exactly as the raw issue rate implies — and their dispersion fell from
19% to 10.6–12.3% once the halves were lengthened and alternated. That is still not a classifier:
the remaining spread needs clock telemetry to stratify, and the bands themselves need labelled
boards.

The absolute rates sit where this line's earlier independent measurements put the card (BF16
8192-cubed GEMM 260–304 TFLOP/s, raw S8 MMA 636.9 TOP/s), and the FP16-accumulate control lands
close to the FP32-accumulating forms rather than above them. The verdict is **indeterminate by
construction**: a classification needs labelled stock and high-rate boards, and
`--probe-reference FILE` takes them as `<mode> <ordinary> <high>` lines, classifying a mode only
when it lies clear of both bands and refusing every other case. Without labels the probe cannot and
must not route a card; it reports what it measured and leaves the stock plan in place.

`--probe-out PATH` now writes the measurement as plain JSON — device, SM count, clock, every mode
with its rate, median, spread and result check, the paired ratios, and the verdict with its rationale —
so a later run on the same card can be compared with it and a labelled board's numbers can be kept
beside the probe that produced them (roadmap 1.2).

`--probe-baseline PATH` closes the loop: it compares the run against such a file and reports, per mode,
how far the rate moved against the larger of the two measured spreads:

```
  bf16xf32: 292.7 against 290.5 (+0.8%, inside the 4.2% band)
  fp16xf32: 291.3 against 290.0 (+0.4%, inside the 8.7% band)
  fp16xf16: 286.9 against 302.7 (-5.2%, inside the 11.6% band)
  s8xs32: 612.5 against 614.2 (-0.3%, inside the 4.5% band)
  same-card verdict: unchanged within the measured spreads
```

That is the one classification this probe can make without labelled boards — whether the card's
arithmetic regime has changed since a measurement it took itself — and it still refuses to say which
regime the card is in.

Its limit is worth stating because two consecutive runs showed it: absolute rates move with the boost
ramp, and back-to-back probes read bf16 304.5 against 284.1 TFLOP/s (+7.2%, outside the spread) and
fp16 301.6 against 284.9 (+5.9%) while the integer mode and the paired ratios barely moved. So the
absolute comparison detects "the card is not doing what it did", and the **paired ratio** is the
quantity to fit a band on — which is why the router uses ratios and why this comparison never decides
a regime.

The same artefact separates this host's slow afternoon from its arithmetic: during the degraded
period the probe still reads **bf16 290.5 TFLOP/s and s8 614.2 TOP/s** with exact outputs, the same
rates as the morning, so the 22% loss in prefill is not in the tensor pipes.

Dispersion is the weak point of the number, not of the check. On an idle host the same probe reports
1.6–6.7% across the four modes, while runs taken beside builds and benchmarks reported 5–17%: the
spread tracks competing load and clock movement on the stock 450 W limit, not the measurement
itself. A qualification would stratify by clock, and `tests/ops/test_throughput_probe.cpp` now
guards the contract that matters — every mode exact, every rate and ratio positive, and an
`indeterminate` verdict whenever no labels are given — skipping with 77 on a box without a usable
device.

**The classification is confidence-rated.** A mode clears a band only by more than twice its own
measured dispersion plus a quarter of the band gap; anything else, including a sample whose interval
overlaps both bands, stays `indeterminate`. The test exercises the three outcomes against synthetic
labels: bands far above the measurement read `ordinary`, bands that straddle it refuse, and no
bands at all refuse. That is the property a stock card depends on — a 10% noisy sample cannot
promote it past a band, and a fast card still needs its labels to be told apart.

## Draft width on task traffic

The bounded agentic suite ran at four DFlash2 widths, six tasks per round, 146,315-token repository
context, two rounds at K2/K4/K6 and three at K7. The draft/accepted counts repeat exactly between
rounds, so the comparison is deterministic rather than a sample:

| drafts a round | wall total | vs K6 | decode median | accepted / proposed |
|---:|---:|---:|---:|---|
| 2 | 36.93 s | +6.8% | 213.9 tok/s | 1,616 / 2,344 (68.9%) |
| 4 | 35.45 s | +2.5% | 217.7 tok/s | 1,867 / 3,660 (51.0%) |
| **6 (default)** | **34.58 s** | — | 213.5 tok/s | 1,984 / 4,938 (40.2%) |
| **7** | **33.53 s** | **−3.0%** | 210.4 tok/s | 2,005 / 5,614 (35.7%) |

Acceptance falls monotonically with width — 69% at K2 to 36% at K7 — and wall time falls with it.
The reason is rounds: K2 spends 1,172 verification rounds to commit 1,616 drafted tokens, K7 spends
802 to commit 2,005, and the per-round cost (target verification, commit, graph launch) is what a
task pays. **Acceptance is therefore the wrong objective on this workload**, and the width should be
chosen by committed tokens per round and wall time, which is what roadmap 7.1 asks for.

K7 is −3.0% against the default K6 with identical submitted results, so it is a candidate default
change; it is not changed here. What it needs: prose and short-reply traffic, where a wide draft
proposes more tokens that a low-survival run rejects, plus the stochastic-quality and tool-call
strata the release contract lists.

A second, decode-dominated cell agrees. At a 204,000-token prompt generating 128 tokens, two runs per
width:

| drafts a round | decode median | accepted / proposed | prefill |
|---:|---:|---|---:|
| 2 | 269.8 tok/s | 80 / 94 | 7,578.6 tok/s |
| 4 | 337.2 tok/s | 95 / 128 | 7,560.6 |
| 6 (default) | 381.6 tok/s | 100 / 162 | 7,545.6 |
| **7** | **390.6 tok/s** | 102 / 175 | 7,512.5 |

Two independent workloads — a five-call agentic task on a 146K context and a 128-token decode on a
204K prompt — therefore both put **K7 ahead of the default K6** (+2.4% decode rate, −3.0% task wall
time), with prefill unchanged. K2 costs 31% of the decode rate, which is the cost of pricing drafts
by acceptance rather than by committed tokens and rounds.

The short-reply cell is where a wide draft loses. At a 204,000-token prompt generating 32 tokens,
two runs per width, the decode phase takes:

| drafts a round | decode ms (runs) | median | accepted / proposed |
|---:|---|---:|---|
| 2 | 137.1, 139.8 ms | 138.5 ms | 17 / 26 |
| 4 | 122.3, 123.2 ms | 122.8 ms | 20 / 40 |
| **6 (default)** | 117.4, 119.5 ms | **118.5 ms** | 21 / 60 |
| 7 | 120.8, 119.6 ms | 120.2 ms | 21 / 70 |

K7 proposes 70 drafts to commit 21 tokens where K6 proposes 60 for the same 21, and the extra
verification is not repaid: **K7 is 1.4% slower, K4 3.6% and K2 16.9%**. So the width is
workload-dependent in a specific way — wider pays when the reply is long enough for the round
savings to outweigh the extra proposals, and at 32 tokens it does not.

**Disposition: the default stays 6.** Across the three cells the picture is:

| workload | K2 | K4 | K6 | K7 |
|---|---:|---:|---:|---:|
| agentic task, 146K context, ≈300-token replies | +6.8% | +2.5% | — | **−3.0%** |
| decode 128 tokens at 204K | −29.1% | −11.6% | — | **+2.4%** |
| decode 32 tokens at 204K | −14.4% | −3.6% | — | −1.4% |

A fixed width cannot win all three; 6 is the best fixed choice, and the adaptive controller roadmap
7.1 asks for should pick 7 for long replies and 6 for short ones. These three cells give it the
inputs and the control.

**The engine's existing controller does not do that yet.** `--adaptive-mtp` (with `--draft-tokens 7`
as its ceiling) was measured on the same two cells, two runs each:

| reply | fixed 6 | fixed 7 | adaptive (ceiling 7) | adaptive vs fixed 6 |
|---|---:|---:|---:|---:|
| 32 tokens | **118.0 ms** (21/60) | 119.8 ms (21/70) | **114.6 ms** (20/33) | **−2.9%** |
| 128 tokens | **336.3 ms** (100/162) | **328.2 ms** (102/175) | 368.2 ms (95/149) | **+9.5%** |

At 32 tokens the controller does exactly what a length-aware policy wants: it narrows to widths that
commit 20 tokens with 33 drafts instead of 60 and wins. At 128 tokens it *narrows too*, drafting 149
against fixed 6's 162, and that costs it 9.5% — more verification rounds, each with its own fixed
cost, which its survival-and-cost model did not price. Its `MtpAdaptiveSignal` tracks how far drafts
survive; nothing in it knows how many tokens the request still has to produce.

Raising the controller's **startup window** from 3 to 6 was the first hypothesis, and it changes
nothing measurable: 118.8 ms at 32 tokens with 33 drafts (114.6 and 33 before), and 372.4 ms at 128
with 145–151 drafts (368.2 and 149). The controller settles at its *floor* of 3 in both cells, so
where it starts is not the lever — its measured round-cost model prices a wider round as
proportionally worse than a narrower one, which contradicts the fixed-width cells where width 7 is
the fastest round on a 128-token reply. The startup knob was reverted rather than kept as a switch
with no measured effect.

So `--adaptive-mtp` is not a drop-in here, and the fixed-width dilemma stands. The lever is
`MtpRoundCostModel`: pricing each width's round by its measured seconds so the score prefers 7 on a
long reply and 6 on a short one, with the two cells above as its acceptance test.

The second hypothesis was the **evidence ramp**: `MtpAdaptiveSignal` blends its prior with the
measurement until a position has four observations, and the prior decays steeply (0.54, 0.16, 0.08,
…), so a 25-round reply may never measure its tail. Trusting one observation instead moves the
128-token cell to 350.3 and 350.2 ms (368.2/369.7 before) and the 32-token cell to 116.9 and
117.9 ms (114.6 before): the same long/short trade the width itself makes, and still 6.7% behind
fixed 7 (328.2 ms). Draft counts barely move (146 against 149), so the controller still settles near
width 3. That knob was reverted too.

The third hypothesis was the **prior**. An MTP chain's survival decays steeply (0.54, 0.16, 0.08, …)
because each step conditions on the one before; a masked drafter proposes a whole block from one
hidden state and its measured survival is close to flat. Starting a DFlash2 or DSpark signal from a
flat prior (0.92, 0.80, 0.66, 0.52, 0.38, 0.24, 0.12) did make the controller widen — 36 drafts
against 33 at 32 tokens, 152 against 149 at 128 — and moved the cells to 352 ms at 128 tokens
(−4.4%) and 119.7 ms at 32 (+4.5%). The same trade a third time, and still above the best fixed
width. That change was reverted as well.

What the three experiments establish: with measured round costs of about 10 ms at width 2 rising to
13 ms at width 7 for 1.7 to 4.1 committed tokens a round, the score of the wide and narrow windows
differs by roughly 3% (0.31 against 0.30), while the controller pays for exploring the difference
with whole rounds. There is no tuning of its prior, its ramp or its starting point that changes that
balance, and all three were measured and reverted. **`--adaptive-mtp` therefore cannot beat the best
fixed width on this workload**, and the fixed default of 6 stands.

**A length-aware rule was tried and then removed.** `NINFER_MTP_REPLY_WIDTH=1` picked the width from the
request's own output budget — seven drafts when the reply might run 96 tokens or more, six otherwise,
on a lone request — and in the harness it was first measured in it reproduced the best fixed width:

| workload | fixed 6 (default) | fixed 7 | reply-width policy |
|---|---:|---:|---:|
| agentic suite wall (six tasks) | 34.58 s | 33.53 s | **33.48 s** |
| 204K prompt, 128 generated tokens | 336.3 ms | 328.2 ms | **323.9 ms** |
| 204K prompt, 32 generated tokens | 118.0 ms | 119.8 ms | **117.2 ms** |

Against the default that is −3.2% of a coding task, −3.7% of a 128-token reply and −0.7% of a
32-token one, with 6/6 tasks submitted and the same draft counts as the fixed arms it matches.

The threshold itself was checked on both sides. At 64 tokens the two widths are **indistinguishable**
— 176.7 ms and 84 drafted either way, because `round_drafts` caps the round by what the row still
needs — so the choice cannot hurt there. At 96 tokens the policy takes seven (126 drafted, against
114 at six) and gives 237.6 ms against 242.5 at six, 2.0%; a 256-token reply runs at 601.5 ms,
425.6 tokens a second, 315 drafted.

| reply tokens | fixed 6 | fixed 7 | reply-width policy |
|---:|---:|---:|---:|
| 32 | 118.0 ms | 119.8 ms | **117.2 ms** (six) |
| 64 | 176.7 ms | 176.7 ms | 176.7 ms (six) |
| 96 | 242.5 ms | 237.8 ms | **237.6 ms** (seven) |
| 128 | 336.3 ms | 328.2 ms | **323.9 ms** (seven) |
| 256 | — | — | 601.5 ms (seven) |

Two alternatives to the budget test were implemented and measured against it, two runs a cell:

| rule | 32 tokens | 128 tokens |
|---|---:|---:|
| the reply's whole budget (kept) | 117.2 ms | **323.9 ms** |
| the budget still remaining | 116.3 ms | 325.8 ms |
| widening only after 32 tokens of output | 117.3 ms | 332.9 ms |

The remaining-budget rule agrees with the kept one inside the 1.5% run-to-run spread. The
progress-gated rule does not: on a 128-token reply it drafted 162 tokens — exactly what fixed 6
drafts — because the 32-token gate and the 96-token budget test are never both true before the reply
is spent, so it delivers only the 1% a mixed-width round gives. Both alternatives were reverted
rather than kept as untested code paths.

**A server that admits concurrent requests must not use it.** Two requests sent at once to a
`--max-concurrency 2` server (7,380-token prompts, 64 tokens each) showed the lone first round
widening before its peer joined: 66 drafted against 70 with the policy off, and 128.7/129.9 ms
against 124.5/124.4. The choice is now gated on `--max-concurrency 1`, and the same pair under the
gate is identical to the policy-off run — 70/70 drafted, 124.3/125.4 ms — while a single request on
a single-request server still widens (175 drafted) for **322.4 ms** at 128 tokens.

With `--adaptive-mtp` also set, the policy stays out of the round (the controller owns the width): a
128-token reply drafts 145 and takes 365.9 ms, the controller's own result, not the policy's 175 and
322.4 ms.

**Removed from the engine.** Re-measured on one harness across prompt lengths it had no reproducible
gain and one clear loss: a 131,072-token prompt with 32 generated tokens takes 95.9 ms of decode at
fixed seven against 103.4 under the rule (+7.8%), and 159,780 gives 91.7 against 91.1 (−0.7%, inside
the spread). Its earlier wins came from a different harness and do not reproduce; a long reply only
ever asked it for the ceiling `--draft-tokens 7` already sets. The batching, drafting and verification
code is back to the width `--draft-tokens` names, and the paragraphs above stay as the record of what
was measured and why it went.

### The FP16 investigation, and what it turned out to be

**Read this section as a trail, not as findings.** The conclusion is above it: FP16 KV at a
131,072-token prompt prefills at 8,019 tok/s on a clean GPU and is qualified. Everything between here
and the correction — a "20× penalty", a "per-chunk cost", a "pacing defect", a "dependence on
generation length" and an "intermittent collapse" — was measured while a previous probe's server was
still holding 96% of the card, and each is withdrawn in turn as the trail reaches it.

The trail begins with what looked like a defect. The same cell on `--kv-dtype fp16` at a
131,072-token prompt never finished, and the server's own log showed it still prefilling after three
and a half minutes — it was slow, not crashed; the client's earlier "remote host closed the
connection" was its own timeout. Probing the boundary:

| format | resident window | prompt | prefill |
|---|---:|---:|---:|
| int8 | 32,768 | 4,096 | 9,013 tok/s |
| fp16 | 32,768 | 4,096 | 9,728 tok/s |
| int8 | 32,768 | 32,768 | 8,688 tok/s |
| **fp16** | **32,768** | **32,768** | **>60 s (under 550 tok/s)** |
| fp16 | 40,000 (prompt stays resident) | 32,768 | 6,100 tok/s |

The cost is paid **per prompt chunk**: the same 32,768-token prompt with `--prefill-chunk 8192` instead of
4096 (four chunks instead of eight) takes fp16 from under 550 to **1,475 tok/s** and its decode from
101.4 to 360.7 ms, while int8 moves only from 8,688 to 9,603 tok/s. Per-chunk, prefix-proportional work
that fp16 pays and int8 does not is therefore the shape of the defect.

**A narrower trigger than the correction below states.** Re-measured hours later with no other server
alive: a 204,000-token prefill again entered the slow state — 100% SM utilisation at 140 W with no
result after four minutes, against 8,400 tok/s normally — while `--host-cache-mib 4096` still left
23,756 of 24,564 MiB in use. So the host cache does not create headroom here (19 GiB of weights plus
the KV planes and workspaces occupy the card), and **near-full VRAM alone is enough** to trigger that
state; a second server is one way to reach it, not the only one. The 204,000-token cell is therefore
not measurable under this configuration.

**Correction: the penalty was my own overlapping servers.** Three runs of the same cell, each
starting from a clean GPU (no other server, 549–551 MiB of the card in use), report **8,946, 8,951 and
8,938 tok/s** with 55.1–55.9 ms of decode — no instability at all. The runs that collapsed were taken
while a previous probe's server was still alive; one such server holds **23,660 MiB of the card's
24,564** at the default `--host-cache-mib 20480`, because on Windows/WDDM a pinned host allocation is
mapped into the GPU's address space and charged against it. A second instance therefore forces paging,
and a two-byte KV — which doubles both the host KV and its staging copy — trips it sooner. Every
"intermittent FP16 collapse" measurement above is withdrawn as an artifact of that overlap; the
per-chunk, per-length and pacing readings that preceded it are withdrawn with it.

The operational finding that survives is real and worth acting on: **with streamed KV and the default
host cache the engine leaves about 4% of a 24 GB card free**, so any other work on the GPU pages it
catastrophically. The engine now reports that headroom itself at startup:

```
INFO  engine | Qwen4-35B-A3B: only 183 MiB of 24564 MiB device memory left free (99.3%): pinned host
memory is charged against the card on Windows, so another process on it will page this one and
streamed copies will slow down by an order of magnitude; a smaller --host-cache-mib leaves room
```

It is informational, not a policy: nothing is reduced automatically, and the message repeats for
`--host-cache-mib 4096` as well (115–183 MiB free either way), because by the time the engine finishes
reserving, this card is nearly full whatever the host cache holds — the number describes the
configuration's headroom rather than measuring a knob. Turning it into an automatic reduction is what
a memory-aware startup would do next, and needs its own measurement.

**The penalty is intermittent, and fp16-only.** Three repeats of the same cell — a 32,768-token prompt,
16 generated tokens, identical configuration, one fresh server each time — give fp16 **185, 137 and
8,925 tok/s** while int8 gives **8,541, 8,599 and 8,673**. A bisection across eight, twelve, sixteen
and twenty-four generated tokens shows the same pattern with no monotone trend (8,976 / 402 / 8,945 /
835), so the requested length is not the variable; the runs themselves are. What is established is a
failure rate — two of three at this cell, one of three at the eight-token cell, none in the int8
controls — and a magnitude, roughly fifty times slower when it happens.

**The penalty depends on how many tokens the request generates, and lands in its first-token
window.** Two more cells, identical prompt (32,768 tokens), format and configuration, differing only
in the requested generation length, with int8 run as a control at the same length:

| format | generated | prefill (first-token window) | decode |
|---|---:|---:|---:|
| fp16 | 32 | **233 tok/s** | 453.0 ms |
| int8 | 32 | **8,596 tok/s** | 105.6 ms |
| fp16 | 8 | 8,965 tok/s | 39.8 ms |

So the effect is real and fp16-specific, but it is not a *prefill* defect: at eight generated tokens
the same prefill runs at 8,965 tok/s, and the collapse only appears once the request generates enough
rounds. The first-token window a server reports as prefill includes the first decode round, its draft
and verify work and any graph capture, which is where the cost must sit — a reading that also explains
why an experiment that synchronised each prompt chunk appeared to fix it.

**The cost disappears when each prompt chunk is synchronised.** Timing the attention alone, guarded to
prompt chunks so no decode graph is disturbed, changes the whole picture:

| format | attention, whole 32,768-token prefill | prefill with the timing in place | prefill without it |
|---|---:|---:|---:|
| fp16 | **848 ms** (83 calls) | **8,981 tok/s** | 397 tok/s |
| int8 | 992 ms (83 calls) | 8,639 tok/s | 9,861 tok/s |

The attention is not slow in fp16 — it is *faster* than int8's 992 ms — and with one
`cudaEventSynchronize` per prompt chunk the fp16 prefill returns to 8,981 tok/s, within 4% of int8.
So the twenty-fold penalty is a **pacing or ordering pathology** that a host-side sync removes, not a
piece of arithmetic. The instrumentation was reverted; the fix has to replace that blanket sync with
the dependency the chunk actually needs (between the staging copy and the chunk's attention, and
between chunks that reuse the workspace scope).

**The staging copy is not the cost.** Timed directly with events inside `stage()` (temporary
instrumentation, removed after the run): each call copies 8.65 MB in **0.4 ms** — about 21 GB/s — and
there are only a couple of dozen calls in a 32,768-token prefill, so the whole prefix copy is under
10 ms. An nsys attempt at the same boundary produced no CUDA kernel data at all (a 0.1 MB report that
`nsys stats` rejects for lacking kernel rows), so the profiler route needs its own setup work and did
not contribute here.

Three candidates are ruled out by the numbers: the page geometry is dtype-agnostic (`kHostPage`,
`kBlocksPerPage`, `words = row_bytes / 8`), the appends and page copies work in 8- and 16-byte words
whatever the element width, and `stage()`'s whole-prefix copy per layer per chunk accounts for roughly
a tenth of int8's prefill time — twice that in fp16 still leaves an order of magnitude unexplained.
Decode is unaffected (101.4 ms against int8's 107.9 at the same prompt), so the read path per token is
fine. What remains needs a profiler rather than more inference.

The defect is in the **streamed path only**, and it turns on exactly where the streamed path begins.
With `--kv-resident 32768` a 8,192-token prompt prefills at 10,661 tok/s and a 16,384-token one at
5,940, both with the KV still fully resident; a 32,768-token prompt — which the generation pushes past
the resident window — falls under 550. Every other format this session streams at 7,500–8,700 tok/s
at 32K and 204K, so **int8 streaming is fine and fp16 streaming is not**, at roughly fifteen times
the resident cost where a two-byte element would explain two. FP16 long context is therefore unusable
on this path, independent of the draft-width work, which has no FP16 long-context number.

## A corrected route total

The ledger recorded a `MmxMoe` row every time `select_moe_launch` ran, and `moe_matrix_fits_impl` ran it
too — so every capacity question ("does any tile fit this geometry?") was counted as a launch with one
column. Selections now announce only for a product, and `select_matrix_launch` no longer records its
k == 0 workspace query either. Re-measured on the same conditions as the coverage table (8,192-token
prompt, 32 generated, base profile):

| route | chunk 1024 | chunk 2048 | chunk 4096 |
|---|---:|---:|---:|
| `mmq_matrix` | 1,436 | 593 | 891 |
| `mmq_moe` | **2,352** (was 4,704) | 960 | 1,416 |
| `moe_fixed` | 784 | 320 | 472 |
| `hyper_connection` | 812 | 335 | 501 |
| `sparse_attention` | 292 | 238 | 276 |
| `unlock_lt` | 648 (all declined: off) | 225 (all off) | 216 (all off) |
| `kv_read` | 300 | 241 | 280 |
| `kv_stage` | 256 | 40 | 40 |

The `unlock_lt` rows are all **declines with reason "off"** — the base profile leaves the switch off, and
the ledger records the reason a route declined as well as the launch it made, which is what roadmap 0.2
asked for — so those counts describe how often the route was *considered*, not executed.

Only the MoE total moves — every launch had been recorded twice — while the matrix, fixed-reduction,
hyper-connection, sparse and LT totals reproduce exactly.

What each route's rows mean, for reading the counts: `mmq_matrix` = a dense GGUF product, tagged with
the ggml type and whether a measured table chose the tile; `mmq_moe` = the same for routed experts,
tagged with the type, whether the last tile takes a tail, and whether a table or calibration pinned it;
`moe_fixed` = the fixed reduction's variant; `hyper_connection` = plain, grouped inject or fused
norm+inject; `sparse_attention` = page shift in the high byte and whether the call split; `unlock_lt` =
an outcome code (0 hit, 1 off, 2 geometry, 3 alignment, 4 capture, 5 no plan, 6 invalid, 7 submit
failed) — so a row with a non-zero outcome is a decline, and the numbers above are all outcome 1. The coverage *conclusions* are unaffected
(which routes run at which width, and that the tuned switch either fires or does not), but the MoE
count in the tables above is halved and the numbers here supersede it.

## Dense products that leave for cuBLAS (roadmap 2.1)

The roadmap asks how many cuBLASLt plans each caller needs. This engine calls **`cublasGemmEx`**, not
`cublasLtMatmul` — eighteen call sites, none of them Lt — so the answerable question is which products
reach cuBLAS at all and with what geometry. The ledger now records them (`cublas_gemm`, tag 1 = the
bf16 linear path), measured on an 8,192-token prompt at chunk 1,024 with 32 generated:

| rows | columns | k | float output | calls |
|---:|---:|---:|---:|---:|
| 2,048 | 1,024 | 2,048 | no | 5 |
| 8,192 | 1,024 | 2,048 | no | 5 |
| 640 | 1,024 | 2,048 | no | 49 |

Three directibilities, five calls each for the first two and forty-nine for the 640-wide one, all at
`k = 2,048` and all with a bf16 destination; the 1,024 column count is the prompt chunk, so these are
prefill-side calls and a decode step does not reach cuBLAS at all. That matches the roadmap's own guess
of "only 3–5 calls per request reach it" and reduces 2.1 to nothing this fork can tune: there is no
cuBLASLt plan list to key by caller, only a handul of shapes for cuBLAS's own heuristic.

## Sparse-attention geometry, and a tag that could not be decoded (roadmap 3.1)

3.1 asks for the traversal at the widths that actually run. The ledger's `sparse_attention` tag encoded
the kernel in bits 0–3, the page shift in bits 8+, **and the "writes partials" flag in bit 0** — the same
bit as the kernel's low bit — so a split call with partials read as kernel 3, which does not exist. That
made the geometry unreadable: a first pass decoded "page shift 34", which is not a page layout this engine
has. The flag moved to bit 4, and the same 16,384-token run then reads cleanly:

| tag | shift | kernel | partials | `first` | n | calls |
|---:|---:|---|---|---|---:|---:|
| 15,360 | 6 | plain SIMT | no | 19 | 8 | 9 |
| 15,360 | 6 | plain SIMT | no | 4,096 | 8 | 40 |
| 8,720 | 2 | SIMT | yes | 1…7 | 8 | 20–40 each |

### The split is load-bearing, not overhead

The obvious hypothesis from that table is that a call starting at position 1–7 has so few positions
that the split (a second CTA grid plus a merge) costs more than it buys, and that staying on one CTA
would be faster. `NINFER_SM89_SPARSE_NO_SPLIT=1` was added to test it, keeping the arithmetic identical.
Three order-balanced pairs on the 131,000-token cell, 32 generated:

| pair | split, decode | no split, decode | delta |
|---|---:|---:|---:|
| 1 | 417.2 tok/s | 356.8 | **−14.5%** |
| 2 | 423.6 | 355.2 | **−16.2%** |
| 3 | 425.9 | 353.5 | **−17.0%** |

Prefill did not move (7,966–7,998 against 7,968–7,981 tok/s), as it should not — a prompt chunk reads
staged 64-position pages without a split. **The hypothesis is wrong and the split is worth about 16% of
decode**: with eight queries the position range really does need several CTAs, even when the list is
short, because one CTA cannot fill the card. The switch stays as a measurement knob, off by default,
documented with this result so the same change is not proposed twice.

### A second attempt: found the bug, fixed it, and it still does not pay

The first version of the empty-split exit was reverted because every server start failed with
`non-finite masked draft confidence`. The cause turned out to be simple and is worth recording: a CTA
covers `Group` query heads, one per warp, and the exit published a zero-sum slot for **warp 0 only** —
so the other heads' slots kept their garbage, their sums looked positive to the merge, and `expf` of a
garbage maximum produced a non-finite attention output. Publishing one slot per warp fixed it: the
server starts, and perplexity is again identical to six decimals (2.256461 / 9.549237).

Then the measurement, three order-balanced pairs at 131,000 tokens:

| pair | exit on | exit off | delta |
|---|---:|---:|---:|
| 1 | 427.3 tok/s | 427.2 | +0.02% |
| 2 | 424.0 | 422.4 | +0.38% |
| 3 | 423.2 | 422.8 | +0.09% |

**Median +0.09%, which is below this cell's noise.** The saving is real in principle — an empty split no
longer loads and rotates a 256-wide query — but it is not measurable end to end, so by this report's own
rule it is **not retained**: the kernel is back to writing every slot, and its comment records why the
second code path is not there.

So the earlier text below is superseded twice over: the change broke the draft path, and once fixed it
earned no measurable gain.

The next idea was narrower — an empty split publishes a zero-sum slot and returns *before* loading and
rotating its query, since the merge already ignores a slot whose running sum is zero. It builds, the
sparse-attention test passes, and corpus perplexity is **unchanged** (2.256461 / 9.549237 on the slice
above, identical to six decimals). But every server start then failed during CUDA-graph preparation with

```
ERROR qwen4_exp: non-finite masked draft confidence
```

so some consumer other than the merge reads that slot's output floats — the draft/verify chain builds its
graphs there — and leaving them unwritten poisoned it. Two runs reproduced the failure, and it cleared
when the change was reverted. **The change is reverted, and the kernel says so**, with the reason, so the
next attempt starts by finding that consumer instead of re-deriving the idea.

The lesson is worth keeping: perplexity identity is not sufficient evidence for an attention-internals
change. It exercised the scored path and said "identical" while the draft path was broken, and only an
end-to-end start caught it.

### No backend choice exists for that geometry on this card

7.2 asks whether the verification critical path should use a different backend. The tensor-core kernel
is only ever offered to calls that do not split, so an eight-row verification call never sees it. A switch
that offered it was added and measured — and the ledger, with the switch on, showed **no tensor-core row
at all**: on this card the route table declines tensor cores for 16 query heads per KV head with the int8
cache at every token count, so the A/B's +0.83%, +0.12% and +0.23% were noise from a code path that never
ran. The switch is removed and the finding recorded: for this geometry there is no backend to choose
between on an RTX 4090 with an int8 cache, and a card whose table allows it would need the measurement
again.

So the attention work in this workload is **8-row calls**: verification rows over the four-position pool
(shift 2, split with a merge, 200 calls) and the same eight rows over staged 64-position pages (shift 6, no
split). No prompt-chunk attention reaches these kernels at all, which is why the earlier "wide calls"
description did not match what the ledger held.

## The 131,000-token cell re-measured on the restarted host

Three order-balanced pairs, base against `winner`, chunk 4,096, 32 generated:

| pair | base | winner | delta |
|---|---:|---:|---:|
| 1 | 8,455 | 9,326 | **+10.30%** |
| 2 | 8,566 | 8,998 | **+5.04%** |
| 3 | 8,932 | 8,162 | −8.62% |
| median | 8,566 | 8,998 | **+5.04%** (2/3 positive) |

The base arm spans 8,455–8,932 tok/s, in line with the morning's 7,856–8,911 and clearly healthy, so the
cell now stands on its own rather than on a contaminated run. The median gain at 131,000 tokens (**+5.0%**)
is larger than at 16,384 (**+3.0%**), and the negative third pair is the same ±6% spread this cell has
shown all session — which is why the median and the positive count are reported rather than a mean.

## Chunk width against profile (roadmap 6.1)

Each prefill width engages a different set of tuned routes, so the width and the profile interact.
Three order-balanced pairs per cell at 16,384 tokens:

| chunk | base median | winner median | delta median | pairs positive | usable |
|---:|---:|---:|---:|---:|---|
| 1,024 | 7,249 tok/s | 7,394 | **+2.01%** | 2/3 | yes |
| 2,048 | **8,007** | 8,294 | **+2.97%** | 3/3 | yes |
| 4,096 | 4,847 → **9,085** (re-run) | 5,288 → **9,709** | +15.21% (contaminated) → **+3.03%** (1.07, 3.03, 17.00) | 3/3 | yes, after the re-run |

The 4,096 row was re-measured after the host was restarted: base 9,125, 9,350 and 8,779 tok/s against
winner 9,223, 9,634 and 10,271, a **median +3.03%** with all three pairs positive. The earlier figure in
this row came from a degraded baseline and is kept beside it only to show what was replaced. With the
row filled in, the profile's gain is 2.0% at chunk 1,024, 3.0% at 2,048 and 3.0% at 4,096 — flat across
the widths, and the base ladder is 7,249 / 8,007 / 9,085, so **the wider the chunk the faster the
prefill**, monotonically, on a healthy host.

Two things are readable. The profile helps at every width it was tried — +2.0% at 1,024 and +3.0% at
2,048, on top of the +3.38% measured at 4,096 earlier — so its gain is not specific to one chunk size.
And in base mode **chunk 2,048 prefills 10% faster than chunk 1,024** (8,007 against 7,249), which is
the capacity effect 6.1 asks about: the narrower width runs more chunks and engages the routes that do
less per call.

A second, independent ladder at **8,192 tokens** came out of the coverage runs above (single runs, taken
while the host was already slow, so the rates are not comparable with the morning's): base read 6,822
tok/s at chunk 1,024, **7,837** at 2,048 and 7,031 at 4,096. The ordering repeats the 16,384-token
finding — 2,048 ahead of 1,024 by 15% here against 10% there, and 4,096 between them rather than clear
of both — which is the useful part, since an ordering that survives a 22% slower machine is unlikely to
be an artefact of the fast one.

The 4,096 row is not usable: its base arm fell to 4,847 tok/s where the same cell normally reads about
8,900, so the +42.7% outlier is a degraded baseline rather than a gain. A retry with a base gate of
8,500 tok/s could not get one either — six attempts read 4,888, **319**, 6,844, 6,773, 6,765 and 6,913
— so by then the whole machine had entered that regime and further runs would measure the machine, not
the engine. The row stays unmeasured, and the practical gate for future runs is the one the protocol
already names: a 16,384-token base arm must read about 8,900 tok/s, or the machine is not in a state
worth measuring.

## Switch and knob ledger

One row per switch this session touched, with what it changes, what it measured, and where it stands.
Every "off" default here is an opt-in flag, as the roadmap's release gate requires.

| knob | what it changes | measured effect | disposition |
|---|---|---|---|
| `winner` = {SPARSE_TUNE, HC_TUNE, HC_FUSE} | route selection for the three families that matter here | **+3.38% median at 16,384 tokens, 6/6 pairs positive** (+1.22/+3.63/+1.79/+7.74/+7.42/+3.12) and **+3.34% median at 131,000 tokens, 5/6 positive** (+3.43/−6.69/+2.31/+6.30/+3.24/+4.12), both chunk 4096 and order-balanced | candidate, off by default |
| `HC_FUSE` alone | fused hyper-connection norm + inject | **+2.97%** at 204K; **+1.25%** at 16K on chunk 1024, 8/8 pairs positive; logits bit-identical at 159,088 tokens | candidate |
| `SPARSE_TUNE` alone | sparse-attention tier list | **+1.19%** at 204K | candidate |
| `UNLOCK_LT` alone | tensor-core LT projections | +0.28% at 204K | negligible, no action |
| `FIXED_TUNE` alone | fixed-reduction variants | **0.0%** at 16K on chunk 1024 (7,305.0 against 7,306.5), and no call at all at chunk 4096 | removed from the candidate profile |
| `MMQ_TUNE`, `SPARSE_STREAM_TUNE` | quantized matrix / streaming tiles | **zero calls executed** at every chunk width | retired with evidence |
| `MOE_TUNE` | MoE tile shapes | with the ledger's query inflation removed, the MoE route totals **2,352 launches at chunk 1024 where the earlier table counted 4,704** (each launch was recorded twice, once by the capacity query and once by the launch); isolating the switch over three pairs gives **+4.2%, −1.2%, −4.8%** of prefill (16,384 tokens) with identical decode and draft counts — a spread wider than any effect | no measurable effect, leave off; its call count needs re-deriving from a fresh ledger |
| selective staging | copies only the pages a call reads | **−25%** on a 57-token incremental turn, neutral on wide calls; union measured at 1 page for decode against hundreds for a chunk | opt-in, token gate stays |
| store-gain policy | skips an image whose prefix grew little | **−81%** of store time, −53% on a diverging edit, −50% on a return | opt-in |
| store guard | stops storing when a workload never restores | **−15%** on the return after a displacement | opt-in, threshold 8 |
| reply-width rule | width from the request's budget | no reproducible gain, **+7.8% loss** at 131K with a 32-token reply | **removed** |
| `--adaptive-mtp` | controller-chosen width | 32 tokens **−2.9%**, 128 tokens **+9.5%** | not recommended |
| `--draft-tokens 7` | fixed wider draft | **−3.0%** task wall, **+2.4%** decode rate, but **−1.4%** on 32-token replies | operator's choice, default stays 6 |
| `ninfer-calibrate --probe` | arithmetic-regime measurement | bf16 285–309, fp16 275–310, s8 590–613, paired ratios 0.51–0.52 | measurement only, verdict indeterminate without labels |

## The selective stage's real union

The gate on selective staging is a token count (1,024) because the quantity that decides whether the
copy pays — how many distinct pages a call reads — was not measured. It is now counted on the device,
and the first cell (32,768-token prompt, 64 generated, selective staging on, ledger at a one-second
interval so the file lands before the harness stops the server) reports:

```
kv_stage,2,0,3200,19,0,9     the selective route, 9 calls
kv_stage,3,0,1,19,0,5        its union: 1 page, 5 calls
kv_stage,3,0,0,19,0,4        the first calls, before the one-call-late readback had landed
```

### Re-measured on an incremental turn, with the fixed readback

A cached turn on a 200,000-token prefix — a 64-token follow-up, 544 ms, 199,936 tokens reused — with
selective staging on and the ledger writing every second gives, per route:

| row | calls | pages copied |
|---|---:|---:|
| `kv_stage` tag 1, contiguous | 2,484 | 3,241,728 |
| `kv_stage` tag 2, selective | 48 | 153,600 (3,200 per call) |
| `kv_stage` tag 3, union of the previous selective call | 48 | 66,952 |

Pairing each union with the width that measured it — the fix under review above — gives unions of
**1,760 to 2,748 pages** on calls of 147 to 512 tokens, and a union of **0 or 1 page** on the first calls
of a span, where no previous selective call exists. Two thousand pages is 128,000 tokens: on a
200,000-token history a wide call's selection reaches most of the context, which is why the token gate
(≤1,024) exists and why the union-based gate measured worse.

**This corrects an earlier reading.** The "one page" figure in the table above came from a *decode* call,
whose selection is a handful of blocks; a 57-token *incremental prompt* call reaches the whole prefix. The
two shapes must not be conflated, and the earlier text did not distinguish them.

The readback that produced those rows had two defects, found in review and fixed: it read the pinned
host buffer **without waiting for its copy**, so the value was at best the previous call's and at worst
a partially written one, and it recorded the union against the *current* call's width rather than the
call that measured it. The counter is now read only once its transfer has completed (checked with an
event, so nothing stalls) and the ledger pairs a union with its own shape. The qualitative reading
survives, because a union of one page and a union of hundreds cannot be confused, but the per-row
pairing in the table above came from the unsound version.

A decode call on a 32,768-token context reads **one 64-position page** — not the hundreds a
token-count gate imagines — so the token threshold looked like a poor proxy for the work. The zero
rows are real too: the readback is one call behind by design, so the first call of a run always
reports the counter's initial value.

**The per-shape distribution explains why**, and closes the question. Raising the gate above the chunk
size so both shapes stage selectively gives, on that cell:

| call shape (`n`) | union, in pages | in positions | the prefix it would restage |
|---|---:|---:|---:|
| decode (19, 42, 44) | **1** | 64 | thousands |
| chunk, `first` 4,096 | 64–128 | 4,096–8,192 | 4,096 |
| chunk, `first` 8,192 | 192 | 12,288 | 8,192 |
| chunk, `first` 24,576 | 320–384 | 20,480–24,576 | 24,576 |
| chunk, `first` 28,672 | 448–512 | 28,672–32,768 | 28,672 |

A decode call reads one page; a prompt chunk reads **at least its whole prefix and often more**,
because the indexer's selection spreads over the whole context rather than staying behind the call.
So for a wide call the selective copy moves more bytes than the contiguous one, a union-based rule
would have to require `union < prefix` (which never holds there), and the token limit is the right
*shape* of rule even though its units are indirect.

**A gate on that union did not pay.** Replacing the token limit with "selective copies fewer
positions than the prefix it would restage" (decided from the last measured union) gives 117.7 and
114.1 ms of decode on the same cell, where the token limit gives 113.0–113.4 ms; the prefill is
unchanged at 9,141–9,148 against 9,375 tok/s. The reason is visible in the same data: the shapes
alternate — a decode call reads one page, a 4,096-token prompt chunk reads its whole prefix — so a
union measured on one shape predicts the other badly, and the wider call then takes the selective path
it should not. The token limit stays, and the union counter remains as a measurement: it is what
showed the one-page figure and what would size a per-shape rule built on a per-shape union.

## A note on when each number was taken

The host ran at its usual rate (about 8,900 tok/s on a 16,384-token prefill) until roughly 15:40, then
settled about 22% lower — 6,970 tok/s — and did not recover through three cooldowns, the last at 16:40
with the card idle at 34 °C; by 17:24 the same gate read **119 tok/s**, so the decay was progressive
rather than a plateau. Every table above states its own base rate, so a reader can tell which
regime a number came from; nothing measured after 15:40 is compared against a morning figure, and the
cells that could not be measured at all are named in the blocked list rather than filled with a
degraded baseline.

## Corpus perplexity: the profile changes no output (roadmap 9.1)

Two corpus domains scored with the base profile and with the candidate profile
(`SPARSE_TUNE`, `HC_TUNE`, `HC_FUSE`), same artifact, int8 KV, context/stride 4096/2048, n-gram table in
RAM, experts on the device:

| corpus | tokens | base PPL | candidate PPL | base rate | candidate rate |
|---|---:|---:|---:|---:|---:|
| `ninfer/00.txt` | 64,898 | 1.875260 | **1.875260** | 3,083 tok/s | 3,117 tok/s |
| `pg19/00.txt` | 65,484 | 10.387290 | **10.387290** | 3,243 tok/s | 3,283 tok/s |

Each switch alone, against the same corpus (`pg19/00.txt`, 65,484 scored tokens), so that no
individual route hides behind the bundle:

| arm | mean NLL | PPL |
|---|---:|---:|
| base | 2.340583 | 10.387290 |
| `UNLOCK_LT` | 2.340583 | 10.387290 |
| `MMQ_TUNE` | 2.340583 | 10.387290 |
| `MOE_TUNE` | 2.340583 | 10.387290 |
| `FIXED_TUNE` | 2.340583 | 10.387290 |
| `SPARSE_TUNE` | 2.340583 | 10.387290 |
| `SPARSE_STREAM_TUNE` | 2.340583 | 10.387290 |
| `HC_TUNE` | 2.340583 | 10.387290 |
| `HC_FUSE` | 2.340583 | 10.387290 |

All nine arms agree to six decimals. That is what these switches are supposed to be — a different tile,
schedule or fusion for the same arithmetic — so any arm that had moved the number would have been a
precision change in disguise, and none did. A side effect worth noting: the figure reproduces exactly
across runs on a machine whose prefill rate had fallen 22%, which is the determinism the protocol wants
and the reason perplexity is a usable check even when throughput is not.

Identical to six decimals on both domains — 130,382 scored tokens — where the earlier check compared
logprobs on eval requests. This is the strongest quality evidence the profile has: it does not perturb
the model's distribution, and it scores 1.1–1.2% faster while doing so. The perplexity tool's own prompt
chunk is 1,024, which is also the width the candidate's fused hyper-connection path was widened to.

## What each KV format costs (roadmap 9.1)

The same corpus and profile, only the cache format changed (`pg19/00.txt`, 65,484 scored tokens):

| KV format | mean NLL | PPL | against fp16 | score rate |
|---|---:|---:|---:|---:|
| `fp16` | 2.340177 | **10.383078** | — | 3,350 tok/s |
| `bf16` | 2.340481 | 10.386227 | +0.03% | 3,490 tok/s |
| `int8` | 2.340583 | 10.387290 | **+0.04%** | 3,246 tok/s |

So the int8 cache the long-context cells were measured with costs four hundredths of a percent of
perplexity — the smallest quantity in this report, and now stated rather than assumed. The order is
monotone (fp16 best, bf16 between, int8 last) as a format's precision would predict, which is the check
that matters: had int8 come out ahead of fp16, one of the two paths would be wrong rather than merely
different. The rates are single runs from the slow period and are not a throughput claim.

## Expert placement changes nothing numerically (roadmap 9.1)

The engine claims a CPU thread computes a decode call's expert misses bit for bit as the GPU would.
Scored end to end on the same corpus slice (`pg19/00.txt`, 65,484 tokens, int8 cache):

| placement | CPU share of misses | mean NLL | PPL |
|---|---:|---:|---:|
| device | — | 2.340583 | 10.387290 |
| pinned host | 0 | 2.340583 | 10.387290 |
| pinned host | **half** | 2.340583 | 10.387290 |

Identical to six decimals across all three, including the arm where half of every decode call's expert
misses ran on CPU threads. That is the claim in the architecture document — bit-for-bit equality between
the CPU and GPU expert products — holding over 65,484 scored tokens rather than over a synthetic pair,
and it is why the placement flags are a memory decision with no quality dimension.

## The drafter changes the speed and nothing else (roadmap 9.1)

`bench/ops/spec_exactness.ps1` asks the same three questions of a greedy decoder twice — once with no
drafter and once with one (`--spec dflash2` or `--spec mtp`, `--draft-tokens 6 --draft-min-p 0.6`) — and
compares the answers. Both drafters give the same result:

| drafter | prompt 1 | prompt 2 | prompt 3 |
|---|---|---|---|
| `dflash2` | identical | identical | identical |
| `mtp` | identical | identical | identical |

Verification accepts only what the target model would have produced itself, so a greedy answer must not
depend on whether a drafter proposed tokens. Three prompts at 48 tokens each is a law check, not a
sweep: it shows the accept/reject path is exact, and says nothing about sampled decoding, where
exactness depends on the acceptance correction and has not been tested here.

## Selective staging is now the default (roadmap 3.2)

The incremental turn is the shape an agentic session actually runs, and the page-selective stage pays
there. Three order-balanced pairs, a 64-token increment over a 200,000-token history, cached prefix
199,936 tokens:

Checked for a regression on the prefill-heavy cell too, since the default changed behaviour everywhere:
three order-balanced pairs at 16,384 tokens, staging on against pinned off, read prefill 8,875 / 8,509 /
**8,921** against 8,231 / 9,098 / 8,442 and decode 469.4 / 487.3 / 542.7 against 472.2 / 449.3 / 526.5 —
medians **+9.5%** prefill and **+4.5%** decode but with deltas of +7.8%, −6.5%, +5.7% and −0.6%, +8.5%,
+3.1%, i.e. this cell's spread swamps any effect. One run (a 2,325 tok/s prefill) was the degraded card
and was replaced rather than the cell re-run, as the fast protocol asks. The honest reading is **no
detectable change on the prefill cell**, which is what the 1,024-token gate implies: a prompt chunk never
takes the path.

| pair | selective | contiguous | delta |
|---|---:|---:|---:|
| 1 | 515.1 ms | 563.8 ms | **−8.6%** |
| 2 | 498.8 | 530.3 | **−5.9%** |
| 3 | 494.7 | 530.5 | **−6.8%** |

Median **6.8% faster**, every pair better, and the corpus perplexity with the path on is 2.256461 /
9.549237 — the same six decimals as with it off. A run with no environment variable at all now shows
`kv_stage` tag 2 rows in the ledger (ten calls at each starting block), so the default really does engage
the path rather than merely being compiled in.

The gate width was tested rather than assumed: raising `NINFER_KV_SELECTIVE_STAGE_MAX_TOKENS` to 4,608 so
that 4,096-token prompt chunks also take the path, three order-balanced pairs at 131,000 tokens, gives
prefill deltas of −0.36%, −0.31% and +2.34% and decode deltas of +3.4%, +0.8% and −0.2% — nothing outside
this cell's noise. A wide call's union reaches most of the context, so the copy it saves is small, and the
marking and clearing it adds are not. **The 1,024-token limit stands.**

It is therefore on by default, still gated to calls of 1,024 tokens or fewer, and `NINFER_KV_SELECTIVE_STAGE=0`
pins the contiguous copy. The earlier "−25% on a 57-token turn" figure came from a different cell and is
superseded by these three pairs on the increment this report's agentic cells use.

## Streamed KV does not change the answer (roadmap 3.2)

The branch's central memory optimization keeps the sparse-attention KV in pinned host memory with a
window of blocks on the device. Scored on the same slice with an 8,192-token context, once with the KV
fully device-resident and once with it streaming:

| `--kv-resident` | engine reports | mean NLL | PPL |
|---:|---|---:|---:|
| 8,192 | all resident | 2.256461 | 9.549237 |
| 2,048 | `sparse-attention KV in pinned host memory (82 MiB), 21 MiB of its blocks on the device` | 2.256461 | 9.549237 |

Identical to six decimals with the streaming path demonstrably engaged — the engine log proves the arm
was not silently resident, which is the part that would otherwise make the comparison worthless. So the
restaging, eviction and host round trip are output-neutral, and the long-context cells in this report
were measured on a path that does not perturb the distribution.

## The prefix cache neither changes nor serves stale answers

`bench/ops/cache_neutrality.ps1` sends three greedy requests in one session: the same prompt twice, then
the same prompt with an instruction appended.

```
repeat is identical:      True
changed prompt differs:   True
```

The second request reuses whatever the first left behind and returns the same text, so reuse is
output-neutral; the third differs, so the cache is not answering from a stale entry. The third answer is
in French as asked, which is a small bonus check that the instruction was read and not skipped. (The
console renders its accented characters as mojibake, an encoding artefact of the capture, not of the
output.)

## Functional coding, graded by running the code (roadmap 9.2)

The roadmap listed an isolated code executor as 9.2's prerequisite. `bench/ops/agentic_grade.py` is one:
it asks the server for a function, writes the answer into a fresh temporary directory, and runs the
task's tests in a child Python process (`-S`, cwd the temporary directory, 6 s timeout) that imports
the candidate. Nothing reaches the network or the repository.

Four tasks, greedy decoding, on the restarted host:

| task | what it asks for | tests | result |
|---|---|---|---|
| `nth_prime` | the n-th prime | 3 | **pass** |
| `merge_sorted` | merge two sorted lists without `sorted` | 3 | **pass** |
| `word_counts` | lowercase word counts, punctuation at word ends ignored | 2 | **pass** |
| `run_lengths` | run-length pairs | 2 | **pass** |
| `binary_search` | index or −1, including the empty list | 3 | **pass** |
| `roman` | 1–20 to numerals, `ValueError` below 1 | 4 | **pass** |
| `flatten_once` | one level of nesting | 3 | **pass** |
| `clamp` | limit to a range, `ValueError` when the bounds are reversed | 4 | **pass** |
| `parse_pairs` | `"a=1;b=2"` to a dict, `ValueError` on malformed input | 3 | **pass** |
| `matrix_transpose` | transpose, empty input gives empty | 2 | **pass** |

Tool use is graded the same way, through `--mode tools`: each case offers three functions the server
declares, and the check reads the returned `tool_calls`:

| prompt | expected | got | result |
|---|---|---|---|
| "What is the weather in Berlin?" | `get_weather` with the city | `get_weather({'city': 'Berlin'})` | **pass** |
| "Add 17 and 25." | `add_numbers` with both numbers | `add_numbers({'a': 17, 'b': 25})` | **pass** |
| "How many words are in 'one two three'?" | `count_words` with the text | `count_words({'text': 'one two three'})` | **pass** |
| "Reply with the single word: hello. Do not call any function." | no call | no call | **pass** |

**4 of 4**, including the negative case where the right behaviour is to call nothing — a model that always
emits a call would fail that one. The arguments arrive as parsed JSON with the right types, not as a string
to be repaired.

Four more were added afterwards, and all pass: `deep_sum` (recursion over nesting of any depth, with empty
sublists), `iter_chunks` (a generator that must raise `ValueError` for size 0), `merge_dicts` (override on
collision, neither input modified) and `safe_int` (a default that must survive a value like "4.2" that is not
an integer). The suite now reads **14 of 14**, and a fifth tool case — using `count_words` on a four-word text
and checking the argument is the four words — brings tool use to **5 of 5**.

**10 of 10.** The later six were added to make the suite test something: they cover boundaries (empty
list, reversed bounds, malformed input), error paths the answer has to *raise* rather than tolerate, and
two different string/data transforms — and all ten pass. The answers are also the shape the prompts asked for — trial division for the primes, a
two-pointer merge with no sort call, `str.strip(".,!?;:\"'()[]{}")` for the punctuation rule, in-place
run extension for the pairs — so the score reflects the model's coding rather than a forgiving checker.
This is the first functional coding measurement on this branch, and it is the metric the roadmap cares
most about; it is a small suite, and the honest reading is "no functional failure found on four
representative tasks", not "coding quality measured".

## Sampling laws (roadmap 9.1)

`bench/ops/sampling_laws.ps1` holds the sampler to the laws that are checkable without a statistical
fit — short prompts, so it runs on a host whose prefill rate is poor:

| law | result |
|---|---|
| greedy (`temperature = 0`) is deterministic | three runs, one distinct completion |
| a seed reproduces its stream | two runs at `temperature = 0.9, seed = 7`, identical |
| temperature actually randomises | six seeds at `T = 0.9` gave **6 of 6** distinct completions; six at `T = 1.5` also 6 of 6 |
| `top_k = 1` collapses to greedy | output identical to the greedy run |

These are the laws, not a goodness-of-fit test: they show the sampler is deterministic when it must be,
reproducible per seed, stochastic when it should be, and that the truncation is honoured. Fitting the
distributions themselves would need many hundreds of samples and is not what the roadmap's "sampling
laws" gate asks for.

## A test that depended on how a number printed

One full-suite run reported `ninfer_throughput_probe_test` failing in 1.2 s; alone it passed, and the same
group passed on re-run, so the failure was load-dependent. The cause was in the test, not the probe: to
check that a baseline four times the measurement reads as changed, it searched the probe's own JSON for
the first six digits of each rate, which fails when the same value prints with different precision on a
busier machine. The test now builds that document itself with the rates it wants, so it no longer depends
on formatting at all. Verified: the test passes alone and in the group.

## What an agentic session costs turn by turn

The roadmap's primary metric is time to complete real coding work, so the cached-session shapes were run as a
series: a 16,384-token history, then six turns that each append 64 tokens and generate 64, with the shipped
default (page-selective staging on).

| case | prompt | cached | computed | prompt time |
|---|---:|---:|---:|---:|
| cold first prompt | 16,384 | 0 | 16,384 | **2,062 ms** |
| continuation, one new token | 16,448 | 16,447 | 1 | **6.3 ms** |
| turn 1 … turn 6 | 16,448 → 16,768 | +64 each turn | 1 | **6.3 / 6.5 / 6.6 / 6.9 / 6.7 / 6.9 ms** |
| an edit near the end (diverge) | 16,467 | 15,872 | 595 | **187.5 ms** |
| return to an earlier version | 16,384 | 15,872 | 512 | **160.0 ms** |
| a fresh 1,917-token context (displace) | 1,917 | 0 | 1,917 | **254.6 ms** |

The same series on a **200,000-token** history, which is the other context the protocol names:

| case | prompt | cached | computed | prompt time |
|---|---:|---:|---:|---:|
| cold first prompt | 200,000 | 0 | 200,000 | **26,364 ms** |
| continuation, one new token | 200,064 | 200,063 | 1 | **8.9 ms** |
| turn 1 … turn 6 | 200,064 → 200,384 | +64 each turn | 1 | **8.0 / 7.5 / 7.6 / 7.9 / 8.1 / 8.0 ms** |
| an edit near the end (diverge) | 200,083 | 199,424 | 659 | **859.9 ms** |
| return to an earlier version | 200,000 | 199,936 | 64 | **220.4 ms** |
| a fresh 1,917-token context | 1,917 | 0 | 1,917 | **963.7 ms** |

The continuation is **8 ms against 26 seconds** cold — a factor of about 3,000 — and it does not grow with the
history: 6–7 ms at 16K, 7.5–8.9 ms at 200K. What scales is the work a turn actually creates: 659 recomputed
tokens at 200K cost 860 ms, and a 1,917-token context that has to be read from nothing costs 964 ms.

Two things follow. A continuation costs **6–7 ms** against 2,062 ms for the cold prompt, so what an agent pays
per turn is the edit, not the context: an edit near the end re-computes 595 tokens and costs 187 ms. And the
same series without the selective stage reads 6.5 / 7.4 / 7.0 / 7.0 / 6.7 / 6.5 ms — the same within this
cell's noise, which is consistent with the stage's gain being largest on the 200,000-token history measured
earlier and small here.

## Release-gate summary for review

What this branch would ship, and what is not verified. No merge and no Stable release has been made; this
is the artefact for that decision.

**Shipped as behaviour (on by default, with a documented switch to revert):**

* **Page-selective KV staging** for calls of 1,024 tokens or fewer (`NINFER_KV_SELECTIVE_STAGE=0` pins the
  contiguous copy): a cached turn on a 200,000-token history is **6.8 % faster** (median of three
  order-balanced pairs, every pair better), perplexity identical to six decimals, and the ledger shows the
  path engaged with no environment variable set.
* **Diagnostics and instrumentation** that cost nothing when off: the dispatch ledger, the device headroom
  report, the store-gain policy and store guard, the throughput probe with `--probe-out`/`--probe-baseline`,
  the expert histogram, and the calibration catalog's dense-tile candidates.

**Measured and recorded, not shipped as changes:** every experiment in this report — the switch bundle at
16K, 131K and 500+ pairs of evidence, the attention candidates (split removal −16 % decode, empty-split exit
+0.09 %), the tensor-core offer (never ran on this card), the store policy numbers, the chunk ladder
(2,048 > 1,024 by 15 %, 4,096 the widest measured), and the dense-tile sweep that confirmed the built-in
choice.

**Quality evidence:** teacher-forced logprob parity at 164K/199K, corpus perplexity identical on two domains
and across all nine switch arms, per-KV-format cost (int8 +0.04 %), expert placement and CPU share neutral,
both drafters exact for greedy, streamed KV output-neutral, prefix cache neutral and not stale, sampling
laws, and a functional score of 10/10 on code and 4/4 on tool use.

**Verified again at this gate:** **448 of 448 tests pass.** Seven of them need between 90 and 441 s and pass
when allowed the time — `softmax_attention` 441.1 s, `softmax_attention_quantized_depth` 276.7 s,
`inkling2_kernels` 196.7 s, `linear_stq` 189.8 s, `context_kv_materialize` 155.4 s, `sparse_attention`
113.5 s, `softmax_attention_dflash2` 89.9 s — and the runner's `-Slow` mode runs all seven with a 600 s limit.
Earlier gate runs in this report covered only the first 268 tests because the runner's ranges stopped there;
that bound is gone and the numbers above are the full suite.

**One thing a release decision must account for:** the working tree carries **uncommitted work of the owner's**
that this report did not write and did not measure — a new `runtime/engine/prefill_pacing.h` with `PrefillPacing`
wired into `qwen4_exp_core.cpp` (Flash-Next prompts paced beside a decoding peer), plus `engine_options.h`,
`engine.cpp`, `serve_options.cpp`, `docs/serving.md`, `.codex/hooks` and `AGENTS.md`. It builds. It is not part
of any number here, and it would travel with a merge. Verify it separately or commit it as its own change.

**The upstream reconciliation (0.3) is measured, not assumed:** of the 75 pinned WaveCut commits, 49 were already
present, 7 were ported and tested, 2 were found already present in substance, one family measured **+0.25 %** and
was rejected, and the rest were deferred with a reason each. **B/A = 0.00 %** on prefill throughput against
**C/B ≈ +3.4 %** for the SM89 profile — the roadmap's warning that upstream gains do not add to this card's gains,
with a number behind it.

**Not verified, with the prerequisite named:** 204,000-token cells on a host that can hold them; tensor
parallelism (a second GPU); Linux and CUDA 12.9; a stock card; 24-hour endurance and energy per token (the
committed roadmap still asks for them); the disk-residency Engram prefetch; and a goodness-of-fit test of the
sampling distributions.

## Verification

The full suite passes: four numbered ranges under a 90 s per-test timeout give 100% for tests 1–180 and
98% for 181–268, where the two timeouts — `ninfer_inkling2_kernels_test` (201.7 s) and
`ninfer_sparse_attention_test` (116.2 s) — pass when allowed the time. **Those 268 were only the first 268 of
448 tests**; the full run is recorded in the release-gate summary above. Earlier
open-ended runs had not hung; they were working through those two.

`build-unlock/ci/all-tests.ps1` now runs exactly that — the four ranges, a summary line per range, the
two slow tests named, and `-Slow` to re-run them with a 600 s timeout — so a regression check is one
command instead of an open-ended suite.

## The three open cells, ready to run

`bench/ops/sm89_pending_cells.ps1` holds the cells this session could not finish, behind the health gate
the protocol names. It first runs a ten-second power spot check: a healthy prefill pulls 350–420 W, and
the pathological state shows 100% utilisation at about 130–140 W, so a peak under 200 W stops the run in
ten seconds instead of waiting out a 16,384-token prompt that will not finish — measured here at
**136 W**, which is exactly that state. Past the spot check it measures the 16,384-token base arm and
stops unless it reads at least 8,500 tok/s. Then it runs chunk 4,096's three order-balanced pairs, a fresh union distribution with
selective staging and the ledger writing every second, and the 131,000-token cell's three pairs — each
run waiting until the card shows under 3 GiB in use. Verified here against a degraded host: it read
6,964 tok/s and stopped before spending a single cell on it.

## Blocked cells and their exact prerequisites

Ten months of roadmap cells stay open for reasons outside this host, and each has a concrete missing
piece rather than a vague one:

| cell | prerequisite | evidence |
|---|---|---|
| `--tensor-parallel` | a second CUDA device | `--devices 0,1 --tensor-parallel` fails with "CUDA device 1 does not exist: 1 device is visible" |
| concurrency above one for the width work | a harness that drives two streams as one server's workload and a card with headroom | the two-request probe exists and runs, but with streamed KV the card sits at 96% (this report's headroom line), so a second instance pages |
| Linux + CUDA 12.9 | a Linux host with that toolkit | this build is Windows/WDDM, CUDA 13.4 |
| a stock (non-unlocked) RTX 4090 | the card itself | every number here is from one unlocked card; the probe refuses to classify without labels |
| 24-hour endurance, energy per token | a dedicated host and a power meter | not measured in any cell here |
| any further GPU measurement this session | a restarted or replaced host | five calibrations over an hour read 6,844–6,984 tok/s against 8,900, and the fifth hung on its 16,384-token request |
| functional agentic scoring (HumanEval/MBPP) | an isolated code executor | the suite here scores syntax and submission only |

## Vision, qualified end to end

The artifact carries a Vision tower and the server leaves it off until asked: a chat request with an
image is rejected `HTTP 400 | vision disabled` unless `--vision` (here with
`--vision-residency resident`) is given. With it on, a generated 256×256 PNG with a red square — 1,320
bytes, sent as a data URL — produces:

```
prompt_tokens=102 completion_tokens=24 wall_ms=133
message={"content":"", "reasoning_content":"The user wants the color of the square in one word.
         Looking at the image, the square is clearly red. The", "role":"assistant"}
```

The tower path works: 102 prompt tokens for the image and the question, 133–191 ms of wall time, and
the model names the colour correctly. `content` is empty only because this artifact reasons by
default and the 24-token budget went to `reasoning_content` — a caller either budgets for the
reasoning or sets `--default-reasoning-effort none`, which is what the other harnesses here do.

## FP16 KV at long context, and the width policy under it

Re-measured with the corrected method — one server at a time, a clean GPU confirmed with
`nvidia-smi` before each run, a fresh port per run — because the earlier FP16 numbers were taken
across overlapping instances:

| format | policy | prompt | generated | prefill | decode | drafted |
|---|---:|---:|---:|---:|---:|---:|
| fp16 | off | 131,072 | 128 | **8,019 tok/s** | 379.0 ms | 189 |
| fp16 | on | 131,072 | 128 | 7,958 | 378.4 | 189 |
| int8 | off | 131,072 | 128 | 7,953 | 370.9 | 189 |
| int8 | on | 131,072 | 128 | 7,963 | 369.1 | 189 |
| fp16 | off | 131,072 | 32 | 7,993 | **105.3 ms** | 42 |
| fp16 | on | 131,072 | 32 | 7,989 | 112.7 ms | 42 |

**FP16 KV at a 131,072-token prompt is healthy** — 8,019 tok/s of prefill, marginally ahead of int8's
7,953 and with the same draft counts, so the earlier FP16 findings stay withdrawn and this cell joins
the qualified ones. At 128 generated tokens the width policy is a no-op by construction (its budget
test picks seven, the ceiling, so the rounds and draft counts match the fixed arm exactly).

At 32 generated tokens both arms draft 42 — and that is arithmetic, not a rule that failed to engage:
instrumented, every round reports `steps=6` for a 32-token reply, and seven six-wide rounds draft the
same 42 as six seven-wide ones. The earlier "does not engage in this harness" reading was wrong for
exactly that reason: a draft total cannot separate the two widths when their round counts differ by
one.

With every cell on one harness the rule has **no reproducible gain and one clear loss**:

| prompt | fixed seven | policy (six) | delta |
|---:|---:|---:|---:|
| 131,072, 32 generated | **95.9 ms** | 103.4 ms | **+7.8% slower** |
| 159,780, 32 generated | 91.7 ms | 91.1 ms | −0.7%, inside the spread |

Its earlier "wins" came from a different harness (the profile runner's 204,000-token cells and the
agentic suite) and do not reproduce here. Since a long reply only ever asked it for the ceiling — the
width `--draft-tokens 7` already sets — the rule adds nothing an operator cannot set directly, and can
cost 8% on a short reply. **It is therefore removed from the engine**: the batching, drafting and
verification code is back to the width `--draft-tokens` names, and the measurements above are what
replaced it.

Every row is this artifact, this table, chunk 4096 unless stated, DFlash2 K6, one RTX 4090, Windows
WDDM, CUDA 13.4. "Effect" is a prefill-rate delta against the same-binary `base` arm; decode rate,
draft counts and greedy text were unchanged in every cell unless noted.

| Route | Coverage | Measured effect | Evidence | Disposition |
|---|---|---|---|---|
| `HC_FUSE` (T=2048/4096) | executes | **+2.97%** at 204,000 | 2 order-reversed rounds | candidate, opt-in |
| `HC_FUSE` (T=1024) | executes | **+1.25%** at 16,384, chunk 1024 | 4 balanced pairs | candidate, opt-in |
| `SPARSE_TUNE` | executes at the chunk width | **+1.19%** at 204,000 | 2 rounds | candidate, opt-in |
| `FIXED_TUNE` | executes at T≤1024 | **0.0%** at 16,384, chunk 1024 | 2 pairs | executes, no gain: leave off |
| `UNLOCK_LT` | 3–5 calls per request | +0.28% at 204,000 (inside noise) | 2 rounds | no value at this volume: leave off |
| `HC_TUNE` | hyper-connection tiles, and a gate on the fused path | its own tiles: 713 calls at chunk 1024 give **+0.4%, +7.1%, −6.5%** over three pairs with the base arm spanning 8,008–8,542 tok/s. Its presence: dropping it from the profile costs the fused path its whole gain — **+0.14%** at 204K against **+3.74% and +5.88%** with it | **kept in the profile** as the gate; its own tiles show nothing measurable |
| `MOE_TUNE` | only at chunk 512/2048 | not isolated | — | unmeasured: leave off |
| `MMQ_TUNE` | **zero** at every width | — | ledger, 3 chunk widths | retire from the profile |
| `SPARSE_STREAM_TUNE` | **zero** at every width | — | ledger, 3 chunk widths | retire from the profile |
| `NINFER_KV_SELECTIVE_STAGE` (≤1,024 tokens) | the staged read path | **now the default**; on a 64-token increment over a 200,000-token history, three order-balanced pairs ran 515.1, 498.8 and 494.7 ms against 563.8, 530.3 and 530.5 ms for the contiguous copy — median **6.8% faster**, PPL identical; nothing reproducible on cold prefill or 2,816-token spans | 5 vs 2 runs | candidate, opt-in |
| `winner` = FIXED+SPARSE+HC_TUNE+HC_FUSE, with selective staging | — | **+3.95%** at 16,384 and **+3.1%** at 204,000 (chunk 4096) | 6 pairs / 2 rounds | candidate profile, opt-in |

Quality: teacher-forced logprobs are bit-identical between `base` and the executing switches at
164,358 and 198,918 templated prompt tokens (chunk 4096) and 159,088 (chunk 1024); the selective
staging cells match response hashes exactly after the mapping fix.

Missing cells that block any default change: Linux and CUDA 12.9, a stock (not unlocked) 4090,
Vision and restored images, FP16/rotated/NVFP4 caches at long context, tensor parallelism,
concurrency above one, 24-hour endurance, energy, and the agentic/human-eval task suite.

## Limitations

* One artifact (IQ4_XS) and one table; the IQ3_S artifact, host/disk expert placement, Vision,
  MTP-only and target-only were not measured.
* Two or four pairs per cell, one host, uncontrolled clock/temperature strata; the 16,384-token
  cell shows a first-run position effect that a larger balanced block would have to absorb.
* Greedy 128-token continuations only: no sampling law, no tool use, no agentic session, no
  perplexity or long-position numerics. Byte-identical greedy text is a smoke check.
* The gain is cold-prefill-only. The cached and incremental cells above are inside noise and no
  tuned route executes in them, so this is not evidence for the primary "time to a solved task"
  metric. Restore from an evicted image, prefix cache misses and compaction were not exercised.

## Next

1. Add per-replay attribution and request-phase NVTX spans (restore, cold and incremental prompt,
   draft, verify, commit, first visible token) so phase time reconciles with the kernel trace.
2. Re-run the 16,384-token cell with more balanced pairs to separate position from effect.
3. Take the `hc` + `sparse` pair into the cached and incremental strata (a ≥95%-cached continuation
   replay and a long cached coding session) before any default change; keep both opt-in.
4. Stop billing `MMQ_TUNE` and `SPARSE_STREAM_TUNE` as profile members in the runner and the docs.
