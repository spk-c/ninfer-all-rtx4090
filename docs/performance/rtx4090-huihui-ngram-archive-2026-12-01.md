# RTX 4090 Huihui: source-absent n-gram archive regeneration

2026-12-01, native Windows / WDDM, RTX 4090, driver 621.40. Candidate runtime a6854c9d9 and released v0.1.8 runtime 71b5582b, same Huihui Qwen3.8 27B GSQ-RCO IQ3S Vision DFlash2 artifact. Exact launcher obtained with -CheckOnly: logical 196608, RK8V4, C1, DFlash2 K7, N24/min-match12, P4096, FP16 GDN, hybrid prefix cache, 24576 MiB host cache, Vision overlay, xhigh / thinking cap 16384. Request-level thinking explicitly disabled for this exact-code fixture. Port and log file isolated. Only archive budget flags differ within each pair.

Evidence: [candidate JSON](rtx4090-huihui-ngram-archive-2026-12-01.json), [released binary JSON](rtx4090-huihui-ngram-archive-stable-2026-12-01.json). All model/binary/launcher hashes and actual request settings are included. No private logs or conversation content used.

## Method and correctness

Three paired fresh starts on the candidate, in AB/BA/AB order, ten requests per arm per start. One extra pair on the installed stable release, using the published parameterized runner. Each request asks for a complete 32-entry literal squares or cubes dictionary, without supplying the previous source text. The synthetic workload adapts the existing native ngram archive contract fixture. Greedy temperature zero, seed 42, normal stop required; the expected Python dictionary is checked with AST parsing and literal evaluation, never executed. Explicit per-conversation header identities exercise publication, three same-session repeats, explicit generation-checked fork, unrelated session, reset, distinct source and repeat, and an unbound request. Both arms have the same K7/N24 configuration; the control has no archive. Treatment adds `--ngram-archive-mib 512 --ngram-session-mib 128`.

All 80 requests (60 candidate + 20 stable) completed successfully and passed the expected dictionary check. All 40 paired content hashes match. All requests reported zero prefix-cache-hit tokens and full prompt computation; the archive gain is independent of KV-prefix reuse. Every archive-enabled bound request published a generation; generations 1..9 advanced on every fresh server, the unbound request published none. All positive repeat/fork cases accepted archive proposals (240 of 271 output tokens for squares; 280 of 309 for cubes). The initial seed, unrelated session, reset, distinct first source and unbound requests accepted zero archive tokens. Peak reported archive bytes 261936 (~256 KiB) in this small fixture, not the configured maximum. No cross-session proposal observed.

| Metric | Candidate control | Candidate archive | Stable control | Stable archive |
| --- | ---: | ---: | ---: | ---: |
| Repeated squares median wall s | 0.74945 | 0.41085 | 0.76454 | 0.41082 |
| Repeated squares median decode t/s | 385.47 | 760.49 | 383.53 | 758.80 |
| Repeat/fork median wall s | 0.75794 | 0.41203 | 0.77054 | 0.41082 |
| No-archive-hit median wall s | 0.76926 | 0.76810 | 0.77895 | 0.76711 |
| Correct tasks | 30/30 | 30/30 | 10/10 | 10/10 |

Candidate repeated squares: nine matched comparisons, median paired wall reduction 46.39%, median decode rate +97.29%. No-archive-hit median paired wall reduction -0.21%. Stable one-start-per-arm feasibility: three matched repeats, median paired wall reduction 46.48%, median decode +97.85%. Candidate archive accepted 3720 tokens total, stable 1240. Rates use output count minus the first prefill-sampled token divided by journal decode seconds. The absolute elapsed wall is measured by the HTTP client. This is a deliberately copy-heavy short synthetic scenario with only 66/67 prompt tokens, not a whole-agent throughput result; no cancellation or streaming-archive contract was tested in this round. Source-free regeneration requires the target to know or infer the answer from its actual prompt; archive tokens are proposals only, not additional target context. Do not extrapolate to new code, long reasoning, or compaction-heavy agent workloads.

## Qwen Code 0.25.3 integration path

Inspected installed Qwen Code package source (not chat logs or credentials). OpenAI compatible provider passes generationConfig.customHeaders through buildSessionAwareFetch. The automatic session_id header is restricted to specific HTTPS Alibaba hosts, not loopback. The installed client instead supports explicit dynamic header expansion using a per-request session ID. Its opt-in settings gate is outboundCorrelation.allowDynamicHeaderValues. The installed qwen3.8-27b provider is local loopback; the current gate is unset and customHeaders absent.

Merge this setting into the existing Qwen Code settings object only for the intended local model provider. Preserve all other provider fields and settings. Do not use a fixed session ID across chats or attach this header to remote providers.

```json
{
  "outboundCorrelation": { "allowDynamicHeaderValues": true },
  "modelProviders": {
    "openai": [
      {
        "id": "qwen3.8-27b",
        "generationConfig": {
          "customHeaders": { "X-NInfer-Draft-Session": "${session_id}" }
        }
      }
    ]
  }
}
```

This is a fragment illustrating where to merge the two fields, NOT a full settings replacement. The server requires `--ngram-archive-mib 512 --ngram-session-mib 128`, with no native-session inference needed for the explicit header. Retention is RAM-only, has bounded session/total memory, and is cleared by restart; the identifier is not authentication. With archive enabled, sampled requests use a separate entropy domain, so a caller seed alone is not deterministic. Greedy fixture outputs above are identical.

A local Node smoke imported the actual installed client's exported buildSessionAwareFetch and expandDynamicHeaders, with a mock transport: verified changing session IDs, missing ID (header removed), and disabled opt-in (header removed). Reusable smoke: bench/agentic_ab/qwen_dynamic_draft_header_smoke.mjs. This proves the installed module's behavior, not an end-to-end live Qwen Code agent session.

## Reproduce

From repository root, on idle Windows GPU, explicit launcher that exposes a JSON -CheckOnly mode. Optional --exe selects the isolated candidate. Default selects the launcher's binary. Output directory must contain no existing arm files.

```powershell
py -3.11 bench/agentic_ab/archive_regeneration.py --launcher C:/ninfer-all/Start-NInfer-RTX4090-Optimiert.ps1 --archive 0 --out C:/bench/archive-pilot
py -3.11 bench/agentic_ab/archive_regeneration.py --launcher C:/ninfer-all/Start-NInfer-RTX4090-Optimiert.ps1 --archive 512 --out C:/bench/archive-pilot
```

Repeat with --rep 1, 2 and alternate arm order. Python compile and two live stable arms passed. Keep the candidate's existing session archive implementation; no runtime source change in this report. Actual production launcher and Qwen settings were deliberately left unchanged. Next qualification: real single-agent Qwen Code sessions using explicit dynamic session headers, compaction, edit/copy and novel reasoning, repeated long contexts, cancellation/SSE, and observed archived-token counts. Do not enable by default based solely on a source-absent regeneration microbench.
