# RTX 4090 WaveCut sync qualification

The fork integration includes WaveCut `583eaa7f343cf43bb1f1b4825dfb9baeee0fcdfc` from the common ancestor `4d26602349a95c9de2684219b85ae092c5c7a0f9`. The control source is fork `a5a9733db48a2c2523107111ce457e58b015a964`.

The native Windows x64 Release build uses MSVC 19.51 and CUDA 13.4.92, with SM89, the shared runtime and separate kernel DLL. The archive built from runtime source `a6854c9d9442` passed its integrity check. All six launchers passed `--help` with the Toolkit removed from PATH. The archive SHA-256 is `63a8e9c24f8898eb6acaff3cdd85589933ee8f236e13a6956d108f53030f168c`. The published release remains v0.1.8.

| Contract | Integration | Evidence |
| --- | --- | --- |
| Late reasoning (#507) | Previously integrated | Chat, Responses and Messages schemas |
| Decode-only watchdog (#526) | Previously integrated | Upstream Engine implementation retained; long concurrent watchdog validation pending |
| WDDM host alias (#478) | Previously integrated | Pinned device-alias binding and artifact materialization |
| Prior-message departure (#558) | Integrated | Inkling real-model departure checkpoint test passed |
| Separate-engine device KV occupancy (#555) | Integrated | Load report, request log and metrics CTests |
| Inkling tool-call closing recovery (#569) | Integrated | Inkling frontend test passed |
| Post-thinking sampling (#583) | Integrated | Flint and Inkling frontends and sampling defaults |
| Eager WDDM expert path and kernel headroom (#571, #574) | Integrated | CLI and serve flags exercised; production host-expert soak pending |
| Elastic expert cache copy route (#561) | Integrated | Expert-delivery test passed |
| Build retries, media mirror and MSVC host pass (#598, #597, #542) | Integrated | Fresh configure, MSVC/CUDA compile and local package; remote download interruptions were not induced |

The Inkling shared device-token path provides the same token IDs to the embedding lookup and Rank-1 correction. Rank-1 retains its single-device, resident-expert guard. The native build caught a stale Rank-1 placement reference and the corrected build completed.

The focused native CPU group passed 17 CTests. The Windows DLL, portable runtime, serving client and context-store monitor Python group passed 27 tests with six skips. The wider release suite on native Windows produced 161 passes, 20 skips, 31 failures and 10 teardown errors. Representative failures reproduced on the control source, including unavailable POSIX `os.sysconf`, a Linux executable fixture and temporary-current-directory cleanup. Linux revalidation was unavailable because the configured Ubuntu WSL disk path was missing.

## GPU validation

The initial GPU group on the RTX 4090 (driver 621.40) passed expert delivery, graph planning, Inkling departure replay and Inkling shared prompt. It skipped pressure replay without the opt-in flag and failed the aggregate Qwen hybrid and Inkling span tests. The Qwen stop-string oracle loaded two full 27B engines simultaneously on a 24 GiB board. The Inkling automatic cache held all routed experts, leaving nothing for the prompt-span fixture to stream. With a 512 MiB fixed expert cache, the Inkling span test passed its independent chunked comparison. Pressure replay passed with its opt-in flag set. Loading the two Qwen oracle engines sequentially allowed both stop-string cases to pass. The aggregate Qwen run still reported shared-prefill token and log-probability differences and an MTP log-probability difference with drafting disabled.

On the experimental Rank-1 artifact, DSpark K3 and K5 initially hit an illegal memory access during
CUDA Graph warmup. The fused GGUF activation route had removed the BF16 matrix operand consumed by
the Rank-1 correction. The Rank-1 matrix path now materializes that operand before quantizing it for
the base down projection. Both widths completed 32-token greedy generation after rebuilding, using
the same RK8V4 fixture as v0.1.8. The respective acceptance counts (18 and 20) also matched v0.1.8.
The relinked standalone shared-prompt test passed on the Rank-1 artifact.

All three Qwen hybrid mismatches reproduced on the exact pre-sync fork control with the same
artifact, RK4V4 and FP16 GDN. In shared prefill, token 9175 replaced 9405 in one of four
non-speculative reads on both builds, and the maximum log-probability difference was 1.16878.
With MTP, the maximum difference was 1.81071 on both builds. Disabling MTP drafting also produced
the same readout failure on both builds. These tests remain failed, including the greedy-token
difference. Their tolerances and assertions remain in place.

No performance conclusion follows from this qualification. The matched control build and long-context replay matrix establish that separately.

## SM89 route review

| Upstream work | Applicability before profiling |
| --- | --- |
| #538, #539 | Qwen GGUF producers can write the Q8_1 activation read by vector products, including GDN input projections. These changes apply to mixed GGUF storage; the measured request must still reach a vector route. |
| #543, #552 | The Qwen 27B feed-forward width 17408 and hidden width 5120 remain in the static-K list below SM90. Dynamic K does not become the SM89 default. |
| #546, #551, #553 | The generic multi-product branch chooses SM90 or newer. The explicit GDN and attention gate branches are separate projection paths and need a device trace on this model. |
| #548 | The linear-add specialization takes one column and K=4096. Neither the 27B's hidden width 5120 nor its feed-forward width 17408 qualifies for that specialization. |
| #530, #533, #532, #545 | Shared prompt work, spans and Inkling routing affect the corresponding separate-engine routes. Device-resident runs cannot measure gains from host expert span delivery. |
| #593, #594, #595 | Inkling controller prefill changed FP32 tiles, input scaling and the normalization schedule. Qwen timings do not qualify those paths. |
| #596, #576 | Fused activation quantization can apply to native GGUF MoE. The wider BF16/MXFP8 expert-bank route is distinct from the chosen Inkling IQ1_S and Q2_0 expert banks. |

The BF16 Inkling DSpark fix for upstream #490 is present as 68e7038a3. The upstream commit
reports a greedy comparison on an RTX 4090 using its BF16 drafter and IQ2_S target artifact.
The local IQ3_S replay uses a different component and does not reproduce that qualification.
