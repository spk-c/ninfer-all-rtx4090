# RTX 4090 Huihui launch profile proposals

Status: qualification drafts, 2026-12-03. None of these profiles is approved
for automatic installation. The existing launcher and RC2 remain unchanged.

## Common baseline and scope

Model: Huihui-Qwen3.8-27B-GSQ-RCO-IQ3S-Vision-DFlash2.ninfer.
Artifact SHA256 a410396311ccb27048008a7ccb8a38f91099f6f6a8e10d10bd8baed7248c046a.
Frozen source launcher arguments are in the local qualification evidence
directory, launcher.json (SHA256
b57c4b1ab6865bc1a79ea7d917c17633c811bf0bfcf1f6fa17fcae45bf819c53).
Do not distribute the local absolute paths, private journals or model bytes.
The measured candidate is the isolated c06fea3e5 serving artifact,
not an extracted final release. Preserve the frozen binary across timed
pairs; do not rebuild while the comparison is running.

All proposals retain the actual tested common options:

| Option | Value |
| --- | --- |
| max-context | 196608 |
| kv-dtype | rk8v4 |
| gdn-state-fp16 | enabled |
| spec / draft-tokens | dflash2 / 7 |
| ngram-draft-tokens / ngram-min-match | 24 / 12 |
| prefill-chunk | 4096 |
| kv-lease-growth | enabled |
| use-alt-prefix-caching | enabled |
| device-profile | auto |
| structured-output | enabled |
| vision / vision-residency | enabled / overlay |
| default-reasoning-effort / default-thinking-budget | xhigh / 16384 |
| recover-invariant-failures | enabled |

Retain graph-enabled execution and automatic prefill alignment; do not
enable experimental shared-prefill arithmetic, fused KV copy, alternative
prompt warps, adaptive MTP or disk DirectStorage. Do not copy diagnostic
environment variables into a normal session. Keep loopback binding and
existing logging rotation. The following tables describe deltas from the
frozen launcher, not standalone commands or new product defaults.

## qwen-agent-balanced

Status: leading qualification candidate, NOT released.

| Argument | Proposed value |
| --- | --- |
| --kv-capacity | 196608 (explicit) |
| --kv-headroom-mib | remove flag for explicit capacity |
| --host-cache-mib | 8192 |
| --max-concurrency | 1 |

Leave graph allowance at the existing default. Derive these arguments
with adaptive_replay.arm_arguments(... adaptive=False, host_mib=8192,
kv_capacity=196608, port=..., journal=...). Do not add a headroom argument
to explicit capacity. This is the exact resource policy used in the
current timed comparison, not the original auto/24GiB policy.

Evidence: slot-tail-vision196k and slot-tail-vision196k-repeat: 3/3
successful full-capacity text/vision/return runs with identical cold/return
output digests, 188416 reused prompt tokens, minimum sampled board
reserve 1507 MiB across the three. These precede the timed serving
artifact rebuild; the later runtime change was optional tracing.
timed-agent-900s-pair0: 220 vs217 correct tasks/window, all requests
joined, sampled minimum 1937 MiB candidate. 1087 common requests match
observable work counters, not exact token IDs. Pair1 candidate:
215 correct tasks/window, 216/216 total, 1852 MiB minimum;
RC2 also 215 correct tasks/window, 216/216 total, 1685 MiB minimum.
Common request wall +0.441% candidate, 1081/1081 matching observed
work counters. Third pair passed: 216 vs215 correct tasks/window,
1581/1647MiB minimum board free candidate/RC2.
Final timed summary: three functional and matched observable-work
pairs, median +0.465% throughput, -0.203% common request wall.
5% improvement target not met. host-cache-matched: three short matched
rounds comparing 8/12/24GiB, no material wall advantage of larger cache
on those fixtures. Neither this nor repeated warm fixture throughput
proves an advantage in multi-hour diverse project use.

## qwen-agent-low-latency

Status: WITHHELD. Proposed change to balanced: --max-concurrency 2.
No launch-ready manifest is provided. Do not silently enable C2.
One user session already benefits from C1; C2 is for overlapping
independent requests, not a general single-agent decode optimization.

The native two-codec matrix passed 11/12; RK8V4 coalescing failed
strict fresh-versus-cached output equality with automatic alignment.
Two separate matched-partition tests passed with alignment off, but
that is not a qualifying result for the default alignment setting.
The trace established partition-dependent arithmetic for the failing
fixture, not general numerical equivalence. Shared-prefill experimental
matrix likewise did not qualify unrestricted default activation.
Keep C2-specific shared-prefill changes off.

Required: comparable C1/C2 overlapping requests, actual queue and
SSE gap P50/P95, task correctness, cancellation/lease recovery,
full-context admission, VRAM reserve and matched default-aligned
numerical contract. Keep C1 if these gates are not met.

## qwen-agent-long-context

Status: exploratory automatic-capacity alternative, NOT released.

| Argument | Proposed value |
| --- | --- |
| --kv-capacity | auto |
| --kv-headroom-mib | 1664 |
| --cuda-graph-allowance-mib | 512 |
| --host-cache-mib | 8192 |
| --max-concurrency | 1 |

Derive using graph_budget_startup.arguments(... allowance=512,
automatic=True, host_mib=8192, capacity=196608), then replace the
existing headroom value with1664. Logical context remains196608.
Extra physical pages allow more retained cached prefixes, not a larger
supported context window. Preserve real workload measurements rather
than assuming fixed physical capacity from the automatic policy.

Historical 8GiB mixed vision screen, graph-budget-512-vision-h1664:
2/2 pairs qualified, candidate physical219328 and minimum892/984MiB.
Historical 24GiB text/coding screen, graph-budget-512-h1664-host24g:
0/2 performance-screen passes, median coding wall +4.45%.
Automatic graph allowance512 with headroom1024 failed mixed vision
reserve in both pairs, despite passing short text screen. Do not promote
that smaller headroom. New candidate needs matched 8GiB combined-build
text/coding and mixed vision requalification under automatic capacity.
The automatic policy and larger host cache must not be conflated.

## Promotion and rollback

- Candidate profiles are drafts until the three counterordered timed
  pairs, exact relevant native/Python suite, actual Qwen CLI replay and
  extracted release artifact checks pass. The previous Wavecut comparison
  was not matched on Host restore bytes; rerun final source as needed.
- Minimum sampled board-free floor768MiB. Before an 8GiB Host-cache
  test require at least12GiB available system RAM; this is a startup
  guard, not continuous host-memory enforcement. Reject OOM, illegal
  access, unexpected failed admission, numerical/functional regressions
  and repeated material performance loss.
- The 5% throughput improvement target is not met by the first pair.
  Stability improvement can be evaluated independently, but must not
  be marketed as a large speedup. No profile is promoted by this document.
- On separate authorization, back up both original start scripts and
  record their hashes and current executable path. Keep the existing
  RC2 directory intact. Test the new path and isolated settings first.
  Roll back by restoring the original scripts from the verified backup
  and using the unchanged RC2 binary/configuration; do not delete user
  model weights or persistent cache data. No rollback operation needed
  now because neither production launcher was changed.

Evidence root: local profiles/bench/rtx4090-qwen-roadmap-20261202/.
Full chronological evidence and limitations are in
rtx4090-qwen-upstream-roadmap-results-2026-12-02.md.


## Update: combined-build fixed8 automatic-capacity screen

graph-budget-final-8g completed2/2 functional pairs using the frozen
pre-adaptive-commit serving build. Both policies used8GiB fixed host
cache, logical196608, fixed K7/N24, FP16/RK8V4, unchanged thinking.
Default960MiB graph /1024MiB headroom yielded227008 physical tokens;
512MiB graph /1664MiB headroom yielded219328 (-7680, -3.38%).
Sampled board reserve improved757->988 and818->1132MiB. Both
candidate arms exceeded768MiB floor; control failed once.
All six paired near-limit output hashes matched; all coding aggregate
work counters matched within each pair. A-return restored extra
200540160 bytes (191.25MiB) in both candidate arms despite same
195583 cached tokens, so near-limit restore work was not identical.
Coding wall changes -8.8573%,+1.7805%, median-3.5384%;
near-limit changes pair0 -0.4869/-6.9531/-6.5900% and pair1
+0.8601/+0.2321/+7.3379%. Only1/2 original performance gates passed.
Retain automatic512/1664 as a higher-reserve exploratory option,
not a promoted speed default. Balanced explicit capacity remains
leading proposal. Final combined-build automatic mixed-vision
qualification remains outstanding. The new committed-feedback
runtime needs separate qualification; this evidence predates it.


## Update: automatic capacity not qualified for mixed vision

On committed-feedback runtime783159b3f, both automatic-capacity
policies returned exact text hashes and correct image results in
two counterordered pairs, but board-wide sampled minima were
215/462MiB and1031/356MiB (default/512MiB allowance respectively).
Both candidate arms fail the768MiB floor. No CUDA failures; all
four returns reused195583 prompt tokens. This supersedes the
earlier exploratory reserve recommendation for mixed vision.
Do not install automatic512/1664 as the default. Keep explicit
196608 physical/logical and8GiB host cache as the leading proposal,
pending its repeated mixed-vision verification on the new runtime.


Explicit196608 mixed-vision repeat on committed-feedback runtime:
2/2 candidate-only passes, exact frozen text digest, all6 images
correct, return reuse188416/195584, board minima1523/890MiB.
This supports retaining the balanced explicit-capacity proposal.
Actual-profile short live structured-output conformance also
passed graph/eager. No claim of near-limit structured-prompt
qualification or general performance improvement. Deployment
and release remain separate decisions.
