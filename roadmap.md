# Qwen4 / RTX 4090 ? v0.1.13 current release roadmap

**Status:** local Windows CUDA 13.4 SM89 source candidate qualified for the
tested 200K text profile. Release is not yet published. This compact checklist
supersedes the original research roadmap; all original tasks and historical
evidence were preserved in a verified local archive, and measured results are
in [the report](docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md).
Do not reopen waived benchmarks or unrelated model development.

## Completed for current scope

- [x] Preserve original master and checkpoint 79224fbbc; integrate Wavecut
  3dc64a75 in 9c6ea556, with four conflicts resolved (R01/W01/CT04).
- [x] Native Windows CUDA 13.4 SM89 CLI/server/tests compile; 10 host,
  15 attachment and 8 GPU tests pass (CT01/CT02/GPU02, focused scope).
- [x] Wavecut router, grouped DFlash2 projections, warp selector and GGUF
  kernels qualified together; four matched pairs at 8K/128K/200K, identical
  outputs; 200K average +6.01% (W02?W05/CT05/CT07, accepted scope).
- [x] Record Neroued adapter review with actual QKV/norm-RoPE, SwiGLU, tiled
  head, context and fixed/adaptive experiments; keep default upstream grouped
  paths and experimental alternatives disabled. See deferred work below;
  this does not close every proposed fusion implementation.
- [x] Qwen4 first-token fix, nested reasoning aliases, proposal timing
  aggregation and JSONL telemetry; real-model contracts and focused API
  tests pass (C01/C05/CT01/CT02).
- [x] Retain conservative WDDM cache clamp; process-usage alternative
  tested and rejected for reduced headroom and slower throughput (W09).
- [x] Choose device experts, INT8, all-resident KV, RAM Engram, fixed K6/.6,
  prefill 1024 for the tested long-context text profile; no launcher edit.
- [x] Save benchmark evidence and current draft release notes; reconcile
  historical counts (R03/R04/W11). Initial full CTest: 383 passed, 61 skipped,
  one failed, subsequently passed individually. Latest focused tests separate.
- [x] Local release-tool checks: 31 passed, 11 skipped, 15 subtests passed;
  four PowerShell scripts parse (R02, tooling only).

## Deferred, rejected, or outside current scope (not passes)

| Prior work | Disposition |
|---|---|
| Further 200K pairs, 256K/512K and auto-KV streaming | Waived by maintainer; no more tests requested. Retain source support, no claims. |
| Separate reduced proposal head | Both local models lack it; no reconversion. |
| Tiled head / fused SwiGLU / fused norm-RoPE | Experimental; not promoted. Tiled head reduced scratch but slower; mixed gains elsewhere. |
| Fused dynamic grouped convolution, additional graph/ring/PLE/QSA/GDN/HC fusion, alternative adaptive calibration | Research not completed or superseded by upstream; no new default, no measured benefit claimed. |
| Prefix-cache administrative PR (W06) | Screened, no port needed. Extra reclaim/pressure, graph and cancellation stress beyond current contracts not fully qualified. |
| Other KV precisions, Engram residency, MTP norm, converter recipe | Reviewed/tested on earlier build; INT8/RAM/fixed K6 retained; do not extend results to other artifacts. |
| Unavailable NVTX/CUPTI kernel timelines | Stage/event timing used instead; no fabricated per-kernel counters. |
| Broad stochastic distribution, long retrieval, dense models, pipeline/TP, full-capacity vision | Not qualified by this text test scope. |
| Non-Qwen4 optimizations, unrelated packaging features | Out of scope. |

## Remaining release gates

- [ ] Review and run the actual Windows CUDA 12.9 / Linux CUDA 12.9 and 13.4
  package matrix via existing hosted workflows after source publication is
  approved. Locally blocked: no CUDA12.9 toolkit; Ubuntu WSL missing VHDX.
- [ ] Extended matched Qwen Code workload (CT03/B06), if required for a
  separate agentic quality/performance claim. Baseline 12/12 passed,
  285.781 s, 62,036 tokens; interrupted candidate is not a valid match.
  No claim required for the measured CLI runtime gains.
- [ ] Maintainer approval for source push/PR and immutable release tag;
  build and verify actual archives, then decide stable promotion. Do not
  automatically publish, push, tag or modify the live launcher.

## Reproduction and history

- [Current release draft](docs/releases/rtx4090-v0.1.13.md)
- [Benchmark report](docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md)
- [Sanitized manifest](docs/performance/rtx4090-qwen4-dflash2-2026-12-05-manifest.json)
- Original detailed roadmap preserved locally: roadmap-full-history-20261205-140023.md.
- Raw logs under the existing ignored benchmark directory; do not commit
  model weights, raw agent conversations, private paths or generated binaries.
