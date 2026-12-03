# RTX 4090 Huihui roadmap status (2026-12-03)

Current checkpoint, not a release approval. See the chronological
[results report](rtx4090-qwen-upstream-roadmap-results-2026-12-02.md)
and [source inventory](rtx4090-upstream-inventory-2026-12-02.md)
for detailed evidence. This table supersedes the initial status
table in the results report. A package with incomplete subitems
remains RUNNING/BLOCKED even when its principal hypothesis has
been rejected or its initial implementation passed.

| Package | Disposition | Evidence and remaining work |
| --- | --- | --- |
| R00 | RUNNING | Separate worktree, reversible commits, frozen references, no deployment. Final subitem accounting and release credits still open. |
| R01 | PASS for pinned diagnostic baseline | Four upstream revisions, installed RC2/model hashes and effective settings pinned. Original 24 GiB host ceiling was unsafe in some starts; comparisons use explicitly matched 8 GiB. Not a qualification of every production profile. |
| R02 | RUNNING | Stream contract PR73, synthetic scored read/edit/test and compaction replay, telemetry joins, five short real CLI pairs and three historical 900s pairs completed. Additional long agent sessions waived by user; new-runtime full performance repeat not claimed. |
| R03 | BLOCKED for experimental arithmetic | Target licensing audit, real loading pass, shared-prefill 42/64 strict cases, 24/24 eligible diagnostic split exact. RK8V4 coalescing drift narrowed to prefill partition mismatch. Experimental shared-prefill remains off. Strict arithmetic equivalence and final-source loading recheck remain open. |
| R04 | RUNNING | 8K/32K and paired 32K/128K measured-range Nsight traces, active format inventory and selected IQ3/long attention profiles. Not all requested kernels, phases or near-limit traces covered. |
| R05 | REJECTED for screened routes | PR75 activation staging and IQ3 generic tile/register screens lack material repeatable gains. Not exhaustive of future staging architectures. Keep current route. |
| R06 | ALREADY_PRESENT / BLOCKED | Qwen has existing relevant graph forks; UDP native Q4/Q5 text route is not the dense Huihui GGUF route. No new measured dependency opportunity qualified. |
| R07 | REJECTED for tested alternatives | GQA envelope, Q8 unroll, prompt warp/staging/live-range screens did not justify changing default. Some wider architecture ideas untested. |
| R08 | RUNNING | Existing A8/cuBLAS route review and measured active model metadata. No re-quantization of pinned artifact; grouped-MSE conversion experiment not run. |
| R09 | RUNNING | Committed adaptive survival feedback implemented in 783159b3f; CPU test, old/new fixed/adaptive matched observed-work replay, RK8V4 cancel/partial-stop/recovery pass. RK4V4 repeat-only strict identity failure remains; fixed K7/N24 preferred. Full width/shape matrix not complete. |
| R10 | REJECTED for linear-fold pilot | Independent FP64 oracle and FP16 raw-state replay screen; candidate not bit-exact and no speed win. BF16 storage and broader repeated-round matrix not qualified. |
| R11 | RUNNING | 8/12/24 GiB fixed host screen, auto sizing guard and full-capacity snapshot-tail reclaim fix 28f49794d. Fixed 8 GiB preferred. Full catalog/anchor/cache-miss matrix not complete. |
| R12 | BLOCKED for DirectStorage promotion | Reader error/timeout fallback hardening 2c89ba5c2; actual host reader contract tested. Writable mapped store conflicts with DirectStorage sharing; immutable segments and full restart IO sweep not implemented. Default off. |
| R13 | RUNNING | Exact 196608 capacity and mixed vision pass on both runtime generations. Auto-capacity vision fails reserve floor despite correct output. Codec quality, broader WDDM/residency and longer-context sweep incomplete. |
| R14 | RUNNING | Graph budget/headroom screens, graph/eager protocol checks. Smaller allowance not promoted; auto mixed-vision reserve gate failed. Flat graph migration not qualified. |
| R15 | BLOCKED for C2 promotion | Shared-prefill boundary diagnostics, matched-partition coalescing pass, ordinary auto-alignment strict failure. Keep C1 and experimental paths off; no blanket ragged migration. |
| R16 | PASS for tested protocol fixture | Graph/eager live JSON/tool/stream/cancel/Responses/Anthropic under fixed 196K allocation, 24/24 recorded schema checks, exactly one SSE completion. Actual prompts <=582; broader parser and near-limit fixture coverage remains open. |
| R17 | RUNNING | Normal thinking unchanged. N-gram winner-only optimization fd5d87a80 and NFC ASCII skip ccbad68f8 tested. Flat BPE table already present (b158afe29, current tokenizer.h). No additional long thinking experiments. Archive stays optional. |
| R18 | RUNNING | Pinned Wavecut 6a5a4feb merge in separate qualification tree; common and targeted converters passed. Frozen published d5af4f3 comparison functional, differing restore work. Later upstream sync and model-specific qualification not complete. |
| R19 | RUNNING | Current native bundle prepared; first344 cases289 pass/55 skip, no new skips or failures. Three of five bounded JUnit batches complete; fourth running, final batch controller started. CPU Python983 pass/1 skip before batch-driver additions. Windows package provenance guard and targeted packaging tests pass; final six-command build/archive extraction still required. |
| R20 | BLOCKED for unavailable artifacts | General native and Python compatibility evidence, explicit Huihui tests. Local Inkling Rank1 placeholder is empty. Other artifacts not exhaustively inventoried; no unsupported quality claims. |
| R21 | RUNNING | Work prioritized by P0 correctness and measured SM89 route benefit, GPU serial execution. Independent packaging checks during native tests. |
| R22 | RUNNING | Combined serving build functional and fixed196K/8GiB profile proposal. Additional long agent tests waived; no claimed5% speedup. Current native full regression and actual extracted package checks open; no production switch. |
| R23 | RUNNING | Chronological evidence, source inventory and this current package-status index. Per-subitem final dispositions, complete current-runtime JUnit evidence, release package identity and remaining-blocker report still required. |

The most important demonstrated runtime improvement is reclaiming
idle slot-owned snapshot tails at exact-capacity vision admission.
CPU preparation improvements and the committed adaptive-survival
fix have independent evidence; no measured general 5% agent speedup.
The leading profile remains explicit196608 physical/logical, 8 GiB
host, RK8V4, FP16, fixed DFlash2 K7/N24/min12, P4096, C1,
xhigh/16384. Additional long agent tests explicitly waived.

## Final local candidate qualification (2026-12-03)

The local Windows SM89 release gate supersedes the pending native and archive checks in the table above. Native qualification: 440/440 accounted for, 384 passed, 56 historical skips, zero failures or new skips. Python: 983 passed, one skip in the complete CPU run; 51 Windows release checks passed. Tested portable source 289ea18cdca66fbe7053469c9cc7a9ffc3f9bfda, CUDA 13.4.92, native SM89, six launchers. Archive SHA256: 12581b72bed51d50faa6bb6c7cfb0b2aef9c0d96815c9bd586c9e0c1ebbfd79d. Extracted fixed-196608-token Huihui Vision test passed near-limit fill, 512x512, 1080p and 4K images, and near-limit cache recovery. Windows verifier environment-key fix fbcb849af and master integration a983996eb passed 46 targeted tests; compiled source unchanged from tested candidate. Actual version stamp was rtx4090-qwen-roadmap, not an official v0.1.10 release.

Evidence: adaptive-native-batches/summary.json, final-windows-independent-recheck.xml, final-portable-package/summary.json and extracted-smoke-gate.json in the local roadmap evidence directory. Broad Linux/CI-tool tests on Windows had 24 failures; Linux CI is not qualified by that run. Additional long agent sessions waived by user. No general 5% agent speedup established. Experimental shared-prefill parity, adaptive RK4V4 repeat identity, automatic mixed-Vision reserve, C2 promotion, DirectStorage and unavailable real-model coverage remain open or excluded from the recommended default. Final version-stamped archive requires its own identity checks. No production launcher change or publication is implied by these local results.
