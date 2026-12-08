# Qwen4 device-expert prefill: shared Vision/text scratch (2026-12-05)

Status: **experimental, opt-in only**, not a released archive qualification. The existing
hybrid and device defaults remain unchanged.

## Why the device path was slower

On the measured RTX 4090, the existing grouped device-span allocator found 483-550 MiB
free before graph startup, below its existing 1 GiB minimum reserve. It therefore
selected no span. A 2,048-token group needs about 90.5 MiB of span planes plus 287.6 MiB
of MoE scratch. The independent Vision scratch alone (51.7 MiB) cannot hold even an
ungrouped 2,048-token span (74.3 MiB).

The experimental plan shares the existing 510.1 MiB rank arena across serialized
Vision encoding and grouped MoE. Four expanded rank activation planes also back the
span. Independent merged image embeddings are retained. The plan is selected only
for one sequence, one device, 2048-hidden GGUF device experts with resident Vision,
without loop/tensor paths, and only if both scratch requirements fit and the saved
Vision allocation covers every extra planned plane including alignment slack.
Otherwise the existing allocation policy remains. No clocks, model weights,
KV configuration, draft width or reserve constant change.

Measured plan: 48,693,248 extra bytes versus 54,165,505 saved bytes; group workspace
301,607,424 bytes fits the 534,923,264-byte rank arena. The runtime reports 1,271 MiB
workspace instead of 1,276 MiB. This is a planned allocation reduction, not a guarantee
of additional WDDM headroom.

## Matched serving measurements

Heretic V2 UD-IQ4_XS + matching IQ4_NL Engram, resident Vision (1,024 merged tokens),
204,800 context, INT8 KV with 32,768 positions resident, DFlash2 K6/0.6, prefill chunk
1,024, one server on RTX 4090 / Ryzen 9950X3D / 64 GiB RAM / Windows CUDA 13.4.
Same experimental source binary with the feature disabled (A) or enabled (B).
Fresh server per arm, warm-up excluded, identical greedy prompts, seed 42, 256 output
tokens for the long prompt. Vision, 512-token code and two scored tool tasks follow.
Every long request has zero cached prompt tokens.

| Run | Span | Cold input | TTFT (s) | Long decode (tok/s) | Mixed weighted decode (tok/s) | Free VRAM after start |
|---|---:|---:|---:|---:|---:|---:|
| A2 | none | 128,000 | 19.6815 | 286.972 | 367.402 | 159.1 MiB |
| B2 | 2,048 | 128,000 | 16.9504 | 259.933 | 332.815 | 277.8 MiB |
| B3 | 2,048 | 128,000 | 16.3362 | 291.854 | 360.138 | 222.5 MiB |
| A3 | none | 128,000 | 19.2324 | 283.401 | 360.906 | 244.3 MiB |
| A200 | none | 200,000 | 33.4080 | 265.497 | 352.467 | 251.9 MiB |
| B200 | 2,048 | 200,000 | 27.6854 | 265.616 | 350.829 | 253.9 MiB |

128K mean TTFT: 19.457 to 16.643 s (-14.46%). Mixed pooled decode:
364.13 to 345.94 tok/s (-4.99%); fixed text/vision/code prompts only:
360.33 to 339.41 tok/s (-5.81%). The two candidate runs differ substantially.
200K TTFT: -17.13%; long decode +0.04%; fixed-prompt weighted decode -0.16%
(346.80 to 346.24). Mixed decode -0.46%. Full 200K request wall time:
34.375 to 28.656 s (-16.64%). The 200K result is one pair, not a repeated campaign.

Mixed weighted decode uses summed completed tokens / summed decode seconds;
tool replay outputs can differ in length, so fixed-prompt results are also reported.
The GPU SM median was 2,670 MHz and memory 10,501 MHz in the six measured arms;
desktop VRAM usage and capture size varied. The earlier attempts A1 and B1 belong
to different exploratory builds and are excluded from this comparison.

## Qualification and reproduction

All fixed responses have identical hashes within each long-input comparison; all 12
scored tool tasks passed. The new real-model oracle explicitly requires a 2,048-token
span and compares 1,024-token calls against grouped 2,048-token calls on the same
executor, including DFlash2 resources. BF16 logits were bit-identical and eight
greedy continuation tokens matched. The ordinary hybrid DFlash2 contract test and
the context-budget and launch-config CPU tests also passed.

With a source build containing the candidate, opt in only for the existing device
profile. PowerShell from the repository root:

~~~powershell
$env:NINFER_QWEN4_DEVICE_VISION_SPAN = '1'
$env:NINFER_QWEN4_DEVICE_SPAN_TRACE = '1'
# Historical artifact: download from https://huggingface.co/SPK1337/Qwen4-35B-A3B-Uncensored-Unsloth-NInfer-v3/resolve/legacy-mtp/Qwen4-Heretic-V2-IQ4_XS-Vision-MTP-DFlash2-Q8_0.ninfer
ninfer-serve.exe .\models\Qwen4-Heretic-V2-IQ4_XS-Vision-MTP-DFlash2-Q8_0.ninfer --config configs/rtx4090-qwen4-iq4xs-device.ini
# After stopping that server, restore the normal environment:
Remove-Item Env:NINFER_QWEN4_DEVICE_VISION_SPAN,Env:NINFER_QWEN4_DEVICE_SPAN_TRACE
~~~

The startup trace must report selected=2048 shared=1. Merely setting the environment
variable does not prove selection.

Real-model oracle, with the matching artifact and Engram paths set:

~~~powershell
$env:NINFER_QWEN4_EXP_ARTIFACT = (Resolve-Path .\models\Qwen4-Heretic-V2-IQ4_XS-Vision-MTP-DFlash2-Q8_0.ninfer).Path
$env:NINFER_QWEN4_EXP_NGRAM_TABLE = (Resolve-Path .\models\Qwen4-Engram-IQ4_NL.ninfer).Path
$env:NINFER_QWEN4_EXP_NGRAM_RESIDENCY = 'ram'
$env:NINFER_QWEN4_EXP_EXPERTS = 'device'
$env:NINFER_QWEN4_EXP_TEST_VISION_SPAN = '1'
$env:NINFER_QWEN4_DEVICE_VISION_SPAN = '1'
$env:NINFER_QWEN4_DEVICE_SPAN_TRACE = '1'
ctest --test-dir build-rtx4090 -V -R '^ninfer_qwen4_exp_generate_real$'
~~~

Local raw evidence: profiles/bench/qwen4-v0114/span-experiment/ (per-arm JSONL,
console logs, responses, summaries, GPU CSV, oracle.log, default-regression.log).
The feature is deliberately not the default: the 128K mixed decode regression is
not explained, and the real-model oracle does not establish parity for all prompt
cuts, sampling modes, multimodal combinations or models. More repeated paired
measurements and boundary tests are required before promotion. No timed soak test,
release matrix or release publication was performed.
