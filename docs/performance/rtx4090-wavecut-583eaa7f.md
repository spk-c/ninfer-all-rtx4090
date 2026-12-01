# RTX 4090 WaveCut sync qualification

The fork integration includes WaveCut `583eaa7f343cf43bb1f1b4825dfb9baeee0fcdfc` from the common ancestor `4d26602349a95c9de2684219b85ae092c5c7a0f9`. The control source is fork `a5a9733db48a2c2523107111ce457e58b015a964`.

The native Windows x64 Release build uses MSVC 19.51 and CUDA 13.4.92, with SM89, the shared runtime and separate kernel DLL. The archive built from runtime source `92fd1eb788b0` passed its integrity check. All six launchers passed `--help` with the Toolkit removed from PATH. The archive SHA-256 is `bdbdf5d9d4b952a808a9db1fb8ae1124209f7d474bf6a67c27b8d5522df36489`. The published release remains v0.1.8.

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

The initial GPU group on the RTX 4090 (driver 621.40) passed expert delivery, graph planning, Inkling departure replay and Inkling shared prompt. It skipped pressure replay without the opt-in flag and failed the aggregate Qwen hybrid and Inkling span tests. The Qwen stop-string oracle loaded two full 27B engines simultaneously on a 24 GiB board. The Inkling automatic cache held all routed experts, leaving nothing for the prompt-span fixture to stream. Reruns isolate those requirements. Pressure replay passed with its opt-in flag set.

No performance conclusion follows from this qualification. The matched control build and long-context replay matrix establish that separately.
