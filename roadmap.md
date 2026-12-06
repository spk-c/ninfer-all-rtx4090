# Roadmap — NInfer RTX 4090 / Qwen4

Stand: 6. Dezember 2026. Nur aktive Themen und Entscheidungen stehen hier.
Die vollständigen bisherigen Messreihen, P0–P6, Versuchsanweisungen und
historischen Entscheidungen bleiben im [Archiv vom 05.12.2026](docs/archive/roadmap-2026-12-05.md)
und in den verlinkten Berichten erhalten.

## Aktueller Stand

| Thema | Entscheidung |
| --- | --- |
| Release v0.1.15 | Stable veröffentlicht; Betreiberfreigabe nach erfolgreicher regulärer Build-Matrix, zusätzliche lokale GPU-Tests erlassen. [Release Notes](docs/releases/rtx4090-v0.1.15.md). |
| WaveCut | 45fa9d8 integriert im v0.1.16-Entwicklungsbranch; QSA-Speicherplan, GSQ-RCO-Referenzmodelle, DFlash2-Codebooks und Runtime-Fixes. v0.1.16: Native-Matrix und 16 Text-CLI-GPU-Messungen abgeschlossen; Stable-Freigabe genehmigt. |
| Öffentliche Baseline | Hybrid resident, 13.000 MiB Cache, K6/0,6, INT8 KV/32.768, Chunk 1.024, Kontext 204.800. |
| Lokaler Launcher | Overlay standardmäßig aktiv (14.000 MiB Hybrid-Kandidat), GPU-residente Alternative; Textmodus behält 13.000 MiB. Lokale BAT-Dateien sind nicht öffentliche Defaults. |
| Experimenteller Shared-Span | Resident-only, opt-in. Nicht mit Overlay kombinieren. |
| Kalibrierung | Eingebautes RTX-4090-Profil bleibt Standard; keine Änderung an Afterburner/Takt/Power. |

## Offene Entwicklungs- und Qualitätsaufgaben

| Priorität | Aufgabe | Abnahme |
| --- | --- | --- |
| P1 | v0.1.16 weitere QSA- und Serving-Abnahme | Separater numerischer QSA- und Serving-Smoke; 16 Text-CLI-Zellen und Native-Matrix bestanden. |
| P1 | GSQ-RCO IQ2_S/IQ3_S gegen Heretic V2 IQ3_S/IQ4_XS | Passende Engram-Tabelle; 204800/262144/524288/1048576 Kontext, MTP/DFlash2 soweit kompatibel; getrennte Start- und tatsächliche Prompt-Messungen, VRAM/RAM, TTFT, Decode, Tokenparität und Coding-Tests. |
| P1 | Overlay resident/device und Hybrid 14K gegen 13K kontrolliert wiederholen | Frische Server, A/B und B/A, 65K/128K/200K; Hashes, TTFT, Decode, Speicher. |
| P1 | Media-Prefix-Cache, MTP und Overlay mit gesetztem resident-only Experiment-Schalter | Identische Greedy-Tokens/Logprobs, keine Recovery, korrekte Media-Runden. |
| P2 | Agentische Coding-Qualität | Gleiche Aufgaben, unabhängige Tests, gleiche Budgets; Zeit bis zum akzeptierten Patch statt nur tok/s. |
| P2 | Öffentliche Profilentscheidung | Overlay 14K erst bei wiederholbarem Vorteil und ausreichender Reserve als Default empfehlen. |
| P3 | Upstream regelmäßig prüfen | Relevante Änderungen isoliert integrieren; numerische und Funktionsregressionen prüfen. |

Diese Folgearbeiten sind keine Blocker der ausdrücklich genehmigten v0.1.15-Veröffentlichung.
Gezielte Tests statt zeitbasiertem Dauertest.

## Abgeschlossen (historische Nachweise)

- P0–P6: Messgerüst, Cache/Draft/CPU-Parameter, Quantvergleich und Funktionsabnahme.
  [Vollständiger Bericht](docs/archive/roadmap-2026-12-05.md).
- Residenter Cache 13K: +4,17 % in der ersten gepaarten Messung;
  individuelle OC-Kalibrierung verworfen.
- Device-Prefill-Experiment: numerische Parität bestanden, wegen 128K-Decode-Regression
  opt-in geblieben. [Experiment](docs/performance/rtx4090-qwen4-device-prefill-2026-12-05.md).
- Context-Lookup: reproduzierbarer Vorteil bei wortgetreuer Wiedergabe,
  kein allgemeiner Coding-Speedup. [v0.1.14](docs/releases/rtx4090-v0.1.14.md).
- Overlay: initialer Windows-SM89-Build, fünf CPU-Tests, DFlash2-Vision-Parität,
  residenter Shared-Span-Orakeltest, sechs Serving-Arme, 12/12 Tool-Aufgaben.
  [v0.1.15](docs/releases/rtx4090-v0.1.15.md).
- Reale Coding-Sitzungen: [DurableQueue](docs/performance/rtx4090-qwen4-durablequeue-2026-12-05.md);
  keine kontrollierte Qualitätsparität belegt.

## Referenzen

[Benchmarkindex](BENCHMARKS.md) · [Qwen4-Guide](docs/qwen4-35b-a3b.md) ·
[Historische Roadmap](docs/archive/roadmap-2026-12-05.md) ·
[Release-Prozess](docs/rtx4090-release-matrix.md).
