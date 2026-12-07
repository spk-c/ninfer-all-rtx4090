# RTX 4090 Qwen4 dispatch coverage of the eight SM89 experiments

2026-12-07. RTX 4090 (24,564 MiB, already tensor unlocked), Windows 11 WDDM with hardware-accelerated
GPU scheduling, driver 621.47, CUDA 13.4.92, 450 W limit unchanged. No firmware, clock, voltage,
power-limit or startup-file changes. This report answers the first question of the roadmap: which of
the eight experimental routes the production path actually launches, at which call geometry.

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
capture; per-replay multiplicity is not visible here.

## Coverage by prefill chunk

Hits are launches of the experimental kernel in one 8,192-token request plus the 19-token warm one.
`0` means the switch was enabled and its predicate never matched a real call.

| Switch | chunk 1024 | chunk 2048 | chunk 4096 | Failing term |
|---|---|---|---|---|
| `UNLOCK_LT` | 0 of 648 calls | 5 hits of 360 | 3 hits of 216 | `n∈{2048,4096}` and the m==1024 ⇒ n=k=4096 clause; the only eligible shape is the BF16 (m,2048,2048) projection |
| `MMQ_TUNE` | 0 of 1,436 | 0 of 869 | 0 of 591 | the table names (rows 2048,k 512) and (rows 1024,k 2048); production is rows 256…8192 with k 2048/4096/10240 |
| `MOE_TUNE` | 0 of 4,704 | 394 gate/up of 2,832 | 0 of 1,896 | routed gate/up columns must be 16 or 64; down (q4_k) has no key; the shared expert runs one pair per token |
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

## Next

1. Repeat the chunk-4096 pair with balanced order and more than one length (16,384 and 204,000) to
   establish whether `all` loses prefill time by shortening the sparse or HC route.
2. Add per-replay attribution and request-phase NVTX spans so phase time reconciles with the kernel
   trace (roadmap 0.2).
3. Attribute the two zero-coverage switches in the profile runner rather than leaving them on.
