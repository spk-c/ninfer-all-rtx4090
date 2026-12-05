# Qwen4 auf der RTX 4090 schneller machen

**Ziel:** Die Zeit vom ersten Coding-Auftrag bis zum bestandenen Abnahmetest auf einer RTX 4090 mit 24 GiB senken. Referenz ist der lokale Server mit `Qwen4-Heretic-UD-IQ4_XS-v2-denseonly-Vision-MTP-DFlash2-Q8_0.ninfer`, einem aktiven Coding-Agenten und bis zu 204.800 Kontexttokens einschließlich Ausgabe. Eine Änderung am Standardprofil setzt voraus, dass zuvor gelöste Aufgaben weiterhin bestehen, Tool-Aufrufe funktionieren und Vision verfügbar bleibt.

## Geltungsbereich und Verlauf

Diese Roadmap dokumentiert die nächsten Optimierungsschritte für den lokalen RTX-4090-Coding-Server. Die Startdateien, Rohdaten und Konvertierungsarbeiten sind bewusst lokale Arbeitsartefakte; konkrete lokale Protokollpfade dienen der Reproduktion auf dem Messrechner. Öffentliche Startprofile, Modell-Downloads und technische Hinweise: [Qwen4-Anleitung](docs/qwen4-35b-a3b.md). Die vorherige Release-Roadmap bleibt vollständig in der [Git-Historie](https://github.com/spk-c/ninfer-all-rtx4090/blob/b4ca60429/roadmap.md) erhalten. Die unten aufgeführten Sitzungsergebnisse sind nicht als kontrollierte Paarmessung oder allgemeiner Qualitätsnachweis zu verstehen.

## Ausgangspunkt am 5. Dezember 2026

**Entscheidung:** IQ4_XS V2, Hybrid, K6/0,6 bleibt der Produktionsmaßstab. Das Entwicklungsziel **über 300 gewichtete tok/s** verlangt gegenüber 252,15 rund **19 % mehr Durchsatz** oder bei gleicher Tokenzahl **mindestens 16 % weniger Decode-Zeit** (unter 313 statt 372,38 s). Die Abnahme verlangt zusätzlich kürzere Zeit bis zum bestandenen Patch, vollständige Vision und 204.800 Tokens Gesamtkontext. Ein einzelner Request erreichte bereits 369,29 tok/s.

Der Konvertierungsbericht weist das Zielartefakt als `2531f8a97cf44f5eaa766ff8cf8ca07c` aus. Die 40 Textschichten arbeiten mit Hidden-Size 2.048. Pro MoE-Schicht werden acht von 256 Experten der Breite 512 gewählt. Der angehängte Q8_0-Drafter belegt 539.150.848 Byte und hat fünf Schichten mit einem Attention-Fenster von 2.048 Tokens. Diese Geometrie bestimmt die Expertentests, die sinnvollen Verify-Breiten und den Grenztest für die Fortsetzung einer Sitzung.

| Was vorliegt | Bedeutung für den ersten Versuch |
|---|---|
| Das lokale Artefakt ist 21.957.185.792 Byte groß. „denseonly“ bezeichnet die vom Heretic-Adapter geänderten Gewichte. Das Basismodell ist ein Qwen4-35B-A3B mit gerouteten Experten. Q8_0 bezeichnet hier den DFlash2-Drafter. | Das vorhandene Modell einschließlich Engram-Tabelle unverändert verwenden. Expertenplatzierung ist auch bei dieser Variante ein relevanter Hebel. |
| qwen4.bat (lokaler Launcher) verwendet Host-Experten, **seit 05.12.2026 13.000 MiB angeforderten Expertencache (12.762 MiB effektiv; vorher 12.000 / 11.872)**, DMA-Anteil `auto`, INT8-KV mit 32.768 residenten Tokens, RAM-Engram, Prefill-Chunks von 1.024 und DFlash2 K6 mit `draft-min-p 0.6`. Vision ist standardmäßig resident, die Nebenläufigkeit ist 1. | qwen4-gpu-only.bat (lokaler Launcher) setzt den DMA-Anteil auf 1. Beide Starts behalten die Experten im Host-RAM. Vollständige GPU-Residenz ist die Launcher-Auswahl `device` (`--expert-residency device`), gemessen in P1 und qualifiziert in P6. |
| Beide lokalen Vision-Starts meldeten 11.872 MiB effektiven Expertencache, 4.350 MiB Workspace und 10.986 MiB Engram im RAM. Hybrid meldete außerdem 2.062 MiB gepinnten Sparse-KV, 330 MiB KV auf der GPU, 108 MiB Graphen und 2,04 GiB frei nach Start. | Das sind Startwerte. Unter Last kann WDDM sein Budget ändern. Vor dem Vergleich Binärversion und Argumente über `qwen4.bat vision hybrid --check` festhalten und die Reserve bis zum letzten Bild-/Langkontextturn verfolgen. |
| Ein lokaler IQ4_XS-V2-Kurztest erreichte bei einer Codegenerierung 268,6 Ausgabetokens/s und das Limit von 2.048 Tokens. Der kleine Aufgabenmix ergab 6/12 richtige Antworten mit Thinking aus und 10/12 auf High. Fundstelle im lokalen Arbeitsbereich: `work/heretic-v2/quality-ab-20261205-124948/summary.json`. | Dieses Ergebnis belegt weder einen bestandenen Patch noch die Leistung des heutigen Launchers. Die Tests unten verwenden V2 als eigene Qualitätsreferenz. |
| Der [4090-Bericht, Abschnitte 2 und 14–15](docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md) fand bei **IQ3_S** rund 20–25 % mehr Decode-Durchsatz durch GPU-residente Experten. In einem separaten Vergleich stieg der 200K-Mittelwert nach dem Wavecut-Merge von 286,15 auf 303,35 tok/s bei zwei Paaren und vollständig residentem KV. | Das begründet die Priorität des Platzierungstests. Für IQ4_XS mit residenter Vision, Host-Experten und teilweise residentem KV ist der Gewinn offen. |

## Abgeschlossener Vergleich der realen Coding-Sitzungen

**Hybrid ist die Referenz für die nächsten Versuche.** Beide Sitzungen verwendeten dasselbe IQ4_XS-V2-Artefakt, dieselbe Runtime und dieselben Inferenzparameter bis auf `--expert-dma-share` (Hybrid `auto`, GPU-only `1`). Die Sessionauswertung vom 5. Dezember ergibt:

| Messwert | CPU + GPU (Hybrid) | GPU-only |
|---|---:|---:|
| Mittlere Generierungsgeschwindigkeit | 252,15 tok/s | 232,06 tok/s |
| Generierte Tokens | 93.895 | 52.322 |
| Requests | 117 | 92 |
| DFlash2-Akzeptanz | 27,93 % | 24,25 % |
| Expertencache-Trefferrate | 95,16 % | 95,63 % |
| CPU-Expert-Berechnungen | 539.020 | 0 |
| Transfers vom RAM zur GPU | 386,79 GiB | 573,95 GiB |
| Transfer je Decode-Token¹ | 4,17 MiB | 11,23 MiB |
| Median bis zum ersten Token (TTFT) | 434 ms | 423 ms |

¹ Intervallbasierte Messung einschließlich Prefill-Transfers.

| Kontextgröße laut früherer Auswertung | Hybrid | GPU-only | Hybrid gegenüber GPU-only |
|---|---:|---:|---:|
| 64–96K | 264,5 tok/s | 211,0 tok/s | +25,4 % |
| 96–128K | 255,4 tok/s | 247,7 tok/s | +3,1 % |
| 128–160K | 258,4 tok/s | 245,3 tok/s | +5,3 % |

Hybrid generierte insgesamt **8,7 % schneller** und übertrug je Decode-Token rund **63 % weniger** Daten. Beim ersten Token lag Hybrid im Median 11 ms zurück. Die Sitzungen hatten unterschiedliche Requests, Ausgabelängen und Draft-Akzeptanz. Wie viel des Durchsatzgewinns allein auf die CPU entfällt und ob die Zeit bis zum bestandenen Patch ebenfalls sinkt, lässt sich daraus nicht bestimmen. Für die nächsten Änderungen dienen identische Coding-Turns und bestandene Abnahmetests als Vergleich.

**Messfenster:** Die 232,06 tok/s, 52.322 Tokens und 24,25 % Akzeptanz sind aus den **ersten 92** erfolgreichen GPU-only-Requests reproduzierbar. Die inzwischen vollständige zweite Datei umfasst 177 erfolgreiche Requests, 99.739 Tokens, 236,41 tok/s, 25,40 % Akzeptanz, 425 ms Median-TTFT und 11,82 MiB Expertentransfer je Intervall-Decode-Token. Damit beträgt der beobachtete Hybridvorsprung über beide vollständigen Sitzungen **6,7 %**. Die älteren Kontextzeilen bleiben als historische Werte erhalten. Die unten explizit definierte Gruppierung nach tatsächlicher Promptlänge ergibt andere Werte und ist die Grundlage für künftige Vergleiche.

### Was die 117 Hybrid-Requests tatsächlich zeigen

Quelle sind die drei lokalen Dateien unter `logs/qwen4-iq4xs/20261205-143733-438/`. In `requests.jsonl` stehen 118 Starts, **117 erfolgreiche Abschlüsse** mit `stop_token`, ein `request_error` beim Stoppen des Servers und 102 Durchsatzintervalle. `console.log` bestätigt den Shutdown mit Abbruch laufender Arbeit. Die Intervalle melden **null Engine-Recoveries**. Kein erfolgreicher Request enthielt ein Medium. Die Startkapazität war 204.800, der größte tatsächlich verarbeitete Prompt **157.509 Tokens**. Zwischen erstem und letztem JSONL-Ereignis liegen 511,66 s. Externe Patchtests oder ein Langzeitnachweis sind darin nicht enthalten.

Der gewichtete Durchsatz ist Σ `result.completion_tokens` / Σ `timings_seconds.decode` = 93.895 / 372,383 s = **252,15 tok/s**. Über die 117 Einzelquotienten ergeben sich **Median 238,23**, **P90 285,05** (exklusive lineare Interpolation, Python `statistics.quantiles(..., n=10, method="exclusive")[8]`) und **Maximum 369,29 tok/s**. Bei Abzug des ersten Tokens je Request wie in manchen CLI-Vergleichen wären es 251,83 tok/s. Für das 300er-Ziel gilt die erste Definition. Median-TTFT über alle abgeschlossenen Requests: **434 ms**.

| Gruppierung der erfolgreichen Requests | Anzahl | Ausgabetokens | Gewichtet tok/s | Draft-Akzeptanz | Median-TTFT |
|---|---:|---:|---:|---:|---:|
| Prompt <65.536 | 3 | 623 | 237,55 | 28,82 % | 3.649 ms |
| 65.536–98.303 | 31 | 16.255 | 251,50 | 26,89 % | 471 ms |
| 98.304–131.071 | 51 | 39.666 | 250,61 | 26,54 % | 421 ms |
| Ab 131.072 | 32 | 37.351 | 254,35 | 29,99 % | 435 ms |
| Ausgabe ≤128 | 21 | 2.085 | 166,08 | 13,65 % | 434 ms |
| Ausgabe 129–511 | 49 | 13.200 | 231,64 | 26,16 % | 417 ms |
| Ausgabe 512–2.047 | 34 | 35.040 | 251,63 | 25,98 % | 424 ms |
| Ausgabe ≥2.048 | 13 | 43.570 | 266,34 | 31,38 % | 490 ms |

Die drei großen Kontextgruppen liegen beim Decode nahe beieinander. Die stärkere Trennung folgt hier der **Ausgabelänge**. Alle 21 kurzen Antworten enthielten Tool-Calls, acht davon lagen einzeln bei 7–12 % Akzeptanz. 115 Requests enthielten Tools (134 Aufrufe insgesamt), 115 enthielten Reasoning (61.405 Tokens). Die Gruppen überlappen. Das Log erlaubt keine belastbare Trennung von JSON, Code und Reasoning innerhalb derselben Ausgabe. Die 31,38 % gelten für lange Antworten dieses Mixes. Vier Requests ohne wiederverwendetes Präfix hatten 6.351 ms Median-TTFT, 113 mit Wiederverwendung 433 ms. Das rechtfertigt zwei verschiedene Prefill-Lastfälle.

| Durchsatzintervalle | Anzahl | Expertentreffer | CPU-Routen | Kopiert | MiB je bestätigtem Decode-Token |
|---|---:|---:|---:|---:|---:|
| Nur Decode | 25 | 98,59 % | 144.860 | 101,76 GiB | 3,38 |
| Prefill und Decode | 72 | 94,87 % | 394.160 | 285,03 GiB | 4,55 |
| Nur Prefill | 5 | 84,19 % | 0 | 0,00 GiB im Expertenzähler | – |
| Gesamt | 102 | 62.805.438 / 65.996.808 = **95,16 %** | **539.020** | **386,79 GiB** | **4,17** |

Der Nenner für 4,17 MiB sind **94.961** im Intervall bestätigte Tokens. Die 93.895 Ausgabetokens stammen ausschließlich aus erfolgreich beendeten Requests. Die Zähler erfassen unterschiedliche Grenzen. Die Expertenbytes decken nur Expertentransfers ab. KV-Verkehr, RAM-Latenz und PCIe-Auslastung brauchen eigene Messungen. Ein Intervall mit mehreren Turns liefert keine genaue Transfermenge pro Tool- oder Reasoning-Request.

### Implementierungsstand und Herkunft

| Stand | Bereits vorhanden oder beobachtet | Konsequenz für die Roadmap |
|---|---|---|
| Sessionbuild `9c6ea5565` | Windows SM89, NVCC 13.4.92, Treiber 621.47. Merge von Wavecut `3dc64a75`, einschließlich gruppierter QKV-/Kontextprojektionen, Warp-Top-k, verringerter Tail-Kopien, gestreamtem KV und First-Token-Korrekturen. | Diese Pfade als Baseline verwenden. Die historischen +6,01 % bei 200K stammen aus zwei IQ3_S-Textpaaren mit residenten Experten. Der frühere längere gepaarte Agentenversuch wurde durch einen zweiten Server ungültig. [Integrationsbericht §§14–15](docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md) · [Wavecut-Stand](https://github.com/iamwavecut/ninfer-all/commit/3dc64a75) |
| Öffentliche Stable `rtx4090-v0.1.13` | Tag zeigt auf `165e2b887`; GitHub führt die Veröffentlichung als Stable. Der spätere Promotion-Commit ist `b4ca60429`, der analysierte Checkout `16a39486a`. Zwischen Sessioncommit und Checkout kein Quelldiff in `src/` und `apps/`. | Die getestete lokale EXE meldet weiterhin den Sessioncommit. Paketbuild, DLLs und Werkzeugkette separat identifizieren. Ein Lauf mit exakt heruntergeladenem Releasearchiv bleibt eine eigene Aussage. [Stable-Release](https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/rtx4090-v0.1.13) |
| Neroued `22fefbb37` | DFlash2 und fusionierte Qwen4-Operatoren auf 5090, residentem NVFP4 und anderem Head. Lokale Adaptionen von Cache-Reclaim und Sampling liegen bereits vor. | Die Trennung von Copy-Edit, JSON und festem Korpus übernehmen. SM120-Schedules und 5090-Raten liefern keine SM89-Abnahme. [Backport-Inventar](docs/neroued-sm89-roadmap.md) · [Originalmessung](https://github.com/Neroued/ninfer/blob/22fefbb3784a7416c15b3995a0c1365311b95777/docs/performance/qwen4-35b-a3b.md) |
| Experimentell bzw. zurückgestellt | Norm/RoPE und SwiGLU als Opt-in, Stage-Timing für eager Calls, getilter Head mit früher langsamerem Proposal; alternatives WDDM-Budget verringerte die Reserve. Niedrigeres KV-Format änderte Antworten. | Nur eine tatsächlich dominante Stufe wieder öffnen. Keine pauschale Fusion, Head-Umquantisierung oder Änderung der KV-Präzision für dieses Ziel. [Ergebnisse §§3, 6, 12, 14](docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md) |

### Reihenfolge, Aufwand und Entscheidung

| Priorität | Arbeitspaket und Abhängigkeit | Potenzial und Messgrenze | Aufwand / Risiko |
|---|---|---|---|
| 0 | Hybrid-Binary sichern, Aufgaben und Kontrollpaar A/A festlegen | Macht Messstreuung und Schwankungen der Agentenantworten sichtbar | Klein / gering |
| 1 | Cache gegen KV-Residenz, dann CPU-Threads auf dem besseren Speicherplan | 386,79 GiB Expertenverkehr und 2.062 MiB gepinnter KV machen Speicherplatz und Überlappung plausibel relevant | Klein / WDDM-Paging, RAM-Druck |
| 2 | K2–K7, danach Schwelle und adaptive Breite beim Gewinner aus 1 | Große Unterschiede nach Ausgabelänge; 10,7 % Proposalzeit allein reichen für das Gesamtziel voraussichtlich nicht | Klein für Parameter, mittel für Controller / Qualitäts- und Latenzregression |
| 3 | Prefill-Chunks und Graphen beim besten K; lokale Profilkalibrierung bereits abgeschlossen und verworfen | Vor allem kalte TTFT und Verify-Kosten; historische IQ3_S-Chunkgewinne kosteten Decode-Leistung | Klein bis mittel / weniger Reserve, thermischer Drift |
| 4 | IQ3_S-V2-Geräteexperten und Original-Qwen4 gegen qualifiziertes IQ4_XS | GPU-Residenz kann Transferwartezeit vermeiden. IQ3_S bleibt ein Modellwechsel mit eigener Qualitätsprüfung | Mittel / Kapazität, Coding-Qualität |
| 5 | Nur belegten Engpass entwickeln, danach Finalist mit Bild/200K und gezielten Funktionstests | Größere Eingriffe erst bei End-to-End-Zeitanteil, der die Entscheidung ändern kann | Mittel bis hoch / Numerik, Ressourcen, Stabilität |

**Screeningregel:** Zuerst ein A/A-Paar, danach A/B und bei sichtbarem Vorteil B/A mit demselben Eingabesatz. Als vorab vorgeschlagene praktische Schwelle für eine Defaultänderung gilt mehr als 3 % kürzere Aufgabenzeit und ein Gewinn oberhalb der beobachteten A/A-Streuung, reproduziert an unabhängigen Aufträgen. Neutralen Kandidaten verwerfen, sofern er keine messbare Verbesserung der TTFT oder Speicherreserve bei gleicher Aufgabenzeit bringt. Für Finalisten Ergebnisse pro Aufgabe und Seed, schlechtesten Fall und Median dokumentieren. Eine reproduzierbare Regression einer zugesagten Lastklasse bleibt ein Freigabestopper. Diese Schwellen sind Entscheidungskriterien, keine gemessenen Effekte.

### Offline-Reproduktion der Messwerte

Aus dem Repo-Stamm in PowerShell ausführen. Für Vergleiche mit anderen Logs dieselbe Definition für die erfolgreiche Ausgabe und denselben P90-Schätzer verwenden.

```powershell
@'
import json
from pathlib import Path
from statistics import median, quantiles

path = Path("logs/qwen4-iq4xs/20261205-143733-438/requests.jsonl")
events = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()]
done = [r for r in events if r["event"] == "request_done"]
intervals = [r for r in events if r["event"] == "throughput"]
counts = [r["result"]["completion_tokens"] for r in done]
seconds = [r["timings_seconds"]["decode"] for r in done]
rates = [n / t for n, t in zip(counts, seconds)]
drafts = [r["speculative"] for r in done]
experts = [r.get("experts", {}) for r in intervals]
def total(rows, key):
    return sum(row.get(key, 0) for row in rows)
print("Requests, Tokens, Rate, Median, P90, Max:", len(done), sum(counts),
      sum(counts)/sum(seconds), median(rates), quantiles(rates, n=10)[8], max(rates))
print("Promptmax, TTFT ms:", max(r["result"]["prompt_tokens"] for r in done),
      1000 * median(r["timings_seconds"]["ttft"] for r in done))
print("Hits %, CPU, GiB, Recoveries:", 100 * total(experts,"hits")/total(experts,"routes"),
      total(experts,"cpu_routes"), total(experts,"transferred_bytes")/2**30,
      total(intervals,"engine_recoveries"))
print("Akzeptanz %, Runden, Positionen:", 100 * total(drafts,"accepted_tokens")/total(drafts,"drafted_tokens"),
      total(drafts,"rounds"), list(map(sum, zip(*(r["accepted_per_position"] for r in drafts)))))
'@ | py -3.11 -
```

## Messkampagne v0.1.14 (05.12.2026)

**Aufbau.** 54 Serverarme plus fünf Perplexity-Läufe und vier echte Agentenläufe, jeweils **ein** NInfer-Server auf der freien GPU (Port 8081 für die Kampagnen, 8080 für den echten Agentenlauf), identische Prompts, Seeds, Greedy-Sampling und Ausgabebudgets, Warm-up verworfen. Vorab ein A/A-Paar zur Streuung: 276,835 gegen 276,788 gewichtete tok/s, also **−0,02 %** zwischen zwei identisch konfigurierten Läufen. Gewichteter Durchsatz ist wie oben Σ `result.completion_tokens` / Σ `timings_seconds.decode` aus `requests.jsonl`. Jeder Arm schreibt `args.json`, `console.log`, `requests.jsonl`, `gpu.csv` (SM-/Speichertakt, Leistung, Temperatur, VRAM) und `summary.json`. Treiber und Auswertung: `profiles/bench/qwen4-v0114/arm_runner.py`, `summarize.py`, `analyze_dflash.py`; Rohdaten unter `profiles/bench/qwen4-v0114/campaign{1,2,3,4,5,8}/` und `final/`.

**Fixierter Satz je Arm** (Greedy, `max_tokens` wie angegeben): `code` (Python-Auftrag, 512), `json` (JSONL-Auftrag, 256), `reason` (Logikrätsel mit Thinking, 512), `long65` (65.130-Token-Text, Zusammenfassung, 256), `niah128` (130.059-Token-Retrieval, Antwort `ORCHID=493817; COLOR=COBALT`, 128), `vision` (zwei Bilder, erwartet `2；3；五角星`, 64), `long200k` (200.000-Token-Prompt, 96) und der funktional bewertete Tool-Replay (`bench/agentic_ab/scored_replay.py`, Aufgaben `read` und `mixed`, Seed 42).

### P1 · GPU-Speicher zwischen Experten und Kontext — abgeschlossen

Gleicher Satz, nur die Speicherparameter geändert (Profil `auto`, K6/0,6, INT8-KV, residente Vision):

| Arm | angeforderter Cache | effektiv | `code` | `json` | `reason` | `long65` | `niah128` | gewichtet | Änderung | Transfer | Reserve |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A1 | 12.000 | 11.872 | 307,1 | 355,0 | 287,0 | 205,8 | 325,9 | 276,8 | Bezug | 15,09 GiB | 1,95 GiB |
| A2 | 12.000 | 11.872 | 307,7 | 358,3 | 288,4 | 204,3 | 322,3 | 276,8 | −0,02 % | 14,68 GiB | 1,93 GiB |
| 13.000 | 13.000 | **12.762** | 312,3 | 386,9 | 305,3 | 213,3 | 348,6 | **288,4** | **+4,17 %** | 11,88 GiB | 0,99 GiB |
| 14.000 | 14.000 | 12.762 | 311,6 | 379,9 | 301,5 | 211,4 | 354,8 | 287,5 | +3,85 % | 11,86 GiB | 0,99 GiB |
| 16.000 | 16.000 | 12.762 | 316,2 | 378,7 | 302,3 | 215,1 | 350,9 | 290,0 | +4,74 % | 11,93 GiB | 1,02 GiB |
| KV 65.536 | 12.000 | 11.872 | 309,2 | 358,7 | 291,4 | 204,2 | 273,0 | 278,1 | +0,46 % | 14,90 GiB | 0,95 GiB |
| KV 131.072 | 12.000 | 11.768 | 305,2 | 351,8 | 289,3 | 205,8 | 327,7 | 276,5 | −0,11 % | 15,10 GiB | 0,95 GiB |
| KV `all` | 12.000 | 11.224 | 302,1 | 348,9 | 281,2 | 201,9 | 323,6 | 270,7 | −2,21 % | 17,42 GiB | 0,96 GiB |
| Experten `device` | — | 0 (Gerät) | 364,8 | 450,5 | 356,6 | 251,0 | 419,6 | **342,2** | **+23,6 %** | 0,00 GiB | 0,23 GiB |

**Entscheidungen.**

1. **13.000 MiB anfordern** ist die neue Voreinstellung: 12.762 MiB effektiv statt 11.872, alle fünf Lastklassen schneller, 21 % weniger Expertentransfer und ein um 18 % niedrigerer CPU-Anteil (16.286 statt 19.670 Routen). 14.000 und 16.000 ergeben **denselben** effektiven Cache; der Speicherplan deckelt bei 12.762 MiB, also endet die Größenreihe hier (Auflage der Roadmap: bei identischem effektivem Cache zur KV-Frage übergehen).
2. **KV-Residenz bleibt 32.768.** 65.536 und 131.072 sind neutral (±0,5 %), `all` kostet 1,5 GiB Expertencache und 2,2 % Durchsatz. Der Austausch ist im Startlog sichtbar (Cache 11.224, Pinned-KV 1.448 MiB, Geräteblöcke 1.320 MiB bei KV 131.072).
3. **Vollständig geräteresidente Experten sind der größte Hebel** (+23,6 % auf demselben Satz, 0 Bytes Expertentransfer). Sie kosten aber Kaltprefill: 65.130 Tokens 6,64 statt 8,57 k tok/s (−22,5 %), 200.000 Tokens bei 64.512 wiederverwendeten Präfixtokens: 5,06 statt 7,66 k tok/s (−34 %; TTFT 26,9 statt 17,8 s) und lassen nur 0,19–0,33 GiB VRAM frei. Vision, 200K und Tool-Aufrufe funktionieren dabei (siehe P6).
4. **Vision-Residenz ist bei diesem Modell nicht verhandelbar:** `--vision-residency overlay` und `cpu` brechen den Start mit `Qwen4-35B-A3B runs its Vision tower resident on the device only` ab. Der Gerätearm muss die residente Vision also im knappen Budget behalten; das ist der technische Blocker für mehr Reserve.
5. **WDDM/Paging:** In 54 Armen und rund 60 Serverstarts kein OOM, keine Engine-Recovery, kein Hänger; die Startzeile meldet konsistent `free 0,99 GiB` (Host-Experten) bzw. `0,19–0,33 GiB` (Gerät). Die Telemetrie je Arm liegt in `gpu.csv` (SM-Takt im Median 2.655–2.685 MHz, Speicher 10.501 MHz, Temperaturspitze 63–64 °C).
6. **Aufnahme ins Produktionsprofil:** nur Punkt 1 (Cache 13.000). Geräteexperten bleiben ein ausdrücklich wählbares Profil (`qwen4.bat … device`), weil der Gewinn mit 0,23 GiB Reserve und 22–34 % langsamerem Kaltprefill erkauft wird und die Roadmap Qualität und Stabilität vor Durchsatz stellt.

**Paarige Gegenprobe (umgekehrte Reihenfolge).** Nach der ersten Reihe lief zuerst 13.000, dann 12.000: **288,02 gegen 279,01 gewichtete tok/s, also +3,23 %** für 13.000 MiB (Satz `code`/`json`/`reason`/`long65`/Retrieval). Zusammen mit der ersten Reihe (+4,17 %) liegt der Vorteil in beiden Reihenfolgen außerhalb der A/A-Streuung von 0,02 %; die Antwort-Hashes bleiben gleich.

**Decode bei langem Kontext (128.000-Token-Prompt, 256 Ausgabetokens).** Host, Cache 13.000: 214,0 tok/s, TTFT 15,6 s, Prefill 8,23 k tok/s. Geräteexperten: 260,7 tok/s (+21,8 %), TTFT 19,1 s, Prefill 6,70 k tok/s. Der Platzierungsvorteil bleibt also auch in der längsten gemessenen Kontextklasse bestehen, der Prefill-Nachteil ebenfalls.

**Zusatzkontrollen (05.12.2026).**

- **DMA-Anteil.** `--expert-dma-share auto` gegen `1` (nur GPU) im Paarschema A-B-B-A mit demselben Satz: auto 320,97 und 331,19, dma1 308,86 und 321,91 gewichtete tok/s. Der gepoolte Vorteil von auto (+3,4 %) ist **nicht entscheidbar**, weil das A/A-Paar dieses kurzen Satzes selbst 3,2 % auseinanderliegt (Ursache: nur ~15 s Decode je Arm, Taktanstieg dominiert). Auto bleibt trotzdem Vorgabe: es kopiert mit 8,06 GiB deutlich weniger als die 13,95 GiB des GPU-Anteils 1 (bei Cache 11.872 waren es 15,09 GiB), und der historische Sitzungsvergleich über 92 bzw. 177 Requests lag mit 6,7–8,7 % klar für die Hybridteilung. Ein belastbarer Nachweis bräuchte den langen Satz mit ≥2 Paaren.
- **PCIe unter Last.** Die Telemetrie dieses Laufs zeigt im Leerlauf Gen 2, unter Inferenzlast durchgehend **Gen 4 ×16** (Feld `pcie.link.gen.current` in `gpu.csv`); Leistungs- und Temperaturbegrenzung waren nie aktiv (`sw_power_cap` und `hw_thermal_slowdown` = `Not Active`). Die tatsächliche Auslastung des Links erfasst der Treiber hier nicht, deshalb bleibt „Bytes je bestätigtem Decode-Token“ die Kostenkennzahl (Hybrid 4,17 MiB historisch, 11,88 GiB Transfer im 13.000er-Arm gegen 0 im Gerätearm).
- **CPU-Speicherlatenz** wurde nicht separat gemessen: dafür fehlt im Repo ein Latenzbenchmark, und der CPU-Anteil bewegt die Aufgabenzeit gemessen um weniger als 1 % (Threadzahl 8/12/16/24). Der Aufwand wäre größer als die erreichbare Entscheidung.
- **Streuung.** Der große Satz (2017 Tokens, 16 s Kaltprefill) streut mit 0,02 % im A/A-Paar, kurze Sätze mit 3,2 %. Aussagen unter 3 % stammen deshalb nur aus dem großen Satz oder aus mehreren Paaren.

### P2 · DFlash2 nach Zeit pro bestätigtem Token — abgeschlossen

Cache 13.000 MiB, sonst unverändert; `code`, `json`, `reason`, `long65`, Tool-Replay:

| Arm | K | min-p | gewichtet | Änderung | Akzeptanz | Tokens/Runde | ms je bestätigtem Token |
|---|---:|---:|---:|---:|---:|---:|---:|
| K2 | 2 | 0,6 | 241,2 | −16,3 % | 72,9 % | 2,47 | 4,15 |
| K3 | 3 | 0,6 | 270,2 | −6,2 % | 63,6 % | 2,92 | 3,70 |
| K4 | 4 | 0,6 | 275,2 | −4,5 % | 54,3 % | 3,18 | 3,63 |
| K4 | 4 | 0,0 | 267,0 | −7,4 % | 57,7 % | 3,32 | 3,75 |
| K4 | 4 | 0,5 | 270,0 | −6,3 % | 55,8 % | 3,25 | 3,70 |
| K4 | 4 | 0,7 | 272,1 | −5,6 % | 52,8 % | 3,12 | 3,67 |
| K5 | 5 | 0,6 | 284,3 | −1,4 % | 48,2 % | 3,41 | 3,52 |
| K6 | 6 | 0,6 | 285,6 / 287,6 | Bezug | 41,8 % | 3,51 | 3,50 |
| K7 | 7 | 0,6 | 285,8 | +0,1 % | 36,7 % | 3,56 | 3,50 |
| K7 adaptiv | 7 | 0,6 | 256,2 | −10,3 % | 40,8 % | 3,05 | 3,86 |
| MTP 2 | 2 | 0,5 | 223,9 | −21,6 % | 74,0 % | 2,34 | 4,39 |
| ohne Spekulation | — | — | 145,7 | −49,0 % | — | 1,00 | 6,67 |

**Attribution** (`analyze_dflash.py`, Klassen aus den Requestlogs): die Vorschlagszeit liegt über alle Breiten bei **1,25–1,35 ms je Runde** und damit bei 11–13 % der Rundenzeit; sie wächst mit K praktisch nicht. Die Rundenzeit steigt von 10,24 ms (K2) auf 12,29 ms (K6), die bestätigten Tokens je Runde von 2,47 auf 3,51. Deshalb ist der Wirkungsgrad bis K6 steigend und ab K6 flach. Positionsprofil bei K6: 458/336/231/171/130/103 akzeptierte Tokens auf K1…K6; die letzten beiden Positionen tragen zusammen 233 Tokens (4,5 %) bei, kosten aber je 0,26 ms Verifikation. Long-65K-Aufgaben akzeptieren deutlich schlechter (38 % gegen 63 % bei kurzen Tool-Antworten), weshalb sich eine feste Breite nicht für alle Klassen gleich verhält.

**Entscheidung:** **K6 mit `draft-min-p 0,6` bleibt.** K5 (−1,4 %) und K7 (+0,1 %, innerhalb der A/A-Streuung) rechtfertigen keine Änderung; niedrigere Schwellen sind langsamer, weil die Proposal-Rechnung vor der Konfidenzprüfung läuft. Der adaptive Controller bleibt **opt-in** und ist mit −10,3 % klar unterlegen — die dokumentierte Diagnose „pricet eine breite Runde zu teuer“ bestätigt sich auf IQ4_XS. **Keine Änderung an Controller oder CUDA-Kernels**, weil kein Kandidat den Schwellenwert von 3 % überschreitet.

### P3 · Ryzen- und Runtime-Optimierung — abgeschlossen

Cache 13.000 MiB, Satz `code`, `json`, `long65`, `vision`, Tool-Replay:

| Arm | Einstellung | gewichtet | Änderung |
|---|---|---:|---:|
| Referenz | 16 Threads (Vorgabe) | 280,3 | Bezug |
| Threads 8 | `--expert-cpu-threads 8` | 283,2 | +1,0 % |
| Threads 12 | `--expert-cpu-threads 12` | 282,6 | +0,8 % |
| Threads 24 | `--expert-cpu-threads 24` | 281,9 | +0,6 % |
| Chunk 512 | `--prefill-chunk 512` | 281,6 | +0,5 % |
| Chunk 2048 | `--prefill-chunk 2048` | 227,1 | −19,0 % |
| Chunk 4096 | `--prefill-chunk 4096` | 233,9 | −16,5 % |
| ohne Graphen | `--no-cuda-graph` | 214,7 | −23,4 % |

**Entscheidungen.** Threadzahl ist im Rahmen der Streuung neutral (±1 %), also bleibt die Vorgabe von 16 gepinnten Threads; die CPU trägt je Lauf 12.000–21.000 Routen, ihr Anteil ist nicht kritisch. **CCD-Affinität und V-Cache-CCD werden nicht weiter verfolgt:** es gibt keine Laufzeitoption dafür, und eine Umverteilung kann bei einem Thread-Effekt unter 1 % die Aufgabenzeit nicht über die 3-%-Schwelle heben; die Windows-Topologie bleibt damit eine offene, aber nicht entscheidungsrelevante Frage. **Prefill-Chunks bleiben 1.024:** 512 bringt nichts, 2.048 und 4.096 kosten 17–19 %, weil der Speicherplan den Expertencache auf 9.560 bzw. 9.208 MiB zurücknimmt. **CUDA-Graphen bleiben an** (−23 % ohne sie; die Capture-Pfade werden also tatsächlich wiedergegeben). AVX512-VNNI ist im Startlog bestätigt (`16 pinned threads, avx512-vnni`). Die Afterburner-Kalibrierung aus P3 bleibt abgeschlossen und wurde nicht wiederholt.

### P4 · IQ3_S V2 und Original-Qwen4 gegen IQ4_XS V2 — abgeschlossen

Gleicher Satz, gleiche Platzierung, gleiches KV, K6, residente Vision:

| Modell | Platzierung | gewichtet | frei | Kaltprefill 65K |
|---|---|---:|---:|---:|
| IQ4_XS V2 | Host, Cache 13.000 | 280,3–290,0 | 0,99 GiB | 8,57 k tok/s |
| IQ4_XS V2 | Gerät | 332,9–342,2 | 0,19–0,33 GiB | 6,64 k tok/s |
| IQ4_XS V2 | Gerät, Chunk 512 | 335,1 | 0,33 GiB | 5,11 k tok/s |
| IQ3_S V2 | Host, Cache 13.000 | 290,5 | 1,09 GiB | 7,8 k tok/s |
| IQ3_S V2 | Gerät | 326,0 | 1,48 GiB | 6,9 k tok/s |
| IQ3_S V2 | Gerät, Chunk 512 | 335,5 | 1,55 GiB | 5,4 k tok/s |

Perplexity (gleicher Korpus, `--quick`, Kontext 4.096, Schritt 2.048, INT8-KV, 261.217 bewertete Tokens):

| Modell | gesamt | `ninfer_code` | Bewertungsrate |
|---|---:|---:|---:|
| IQ4_XS V2, Host | 5,357308 | 1,875260 | 1.225,6 tok/s |
| IQ4_XS V2, Gerät | 5,357308 | 1,875260 | 3.110,8 tok/s |
| IQ3_S V2, Host | 5,439749 | 1,890128 | 1.911,7 tok/s |
| IQ3_S V2, Gerät | 5,439749 | 1,890128 | 3.130,8 tok/s |
| Original Qwen4 IQ4_XS (Stock) | 5,296037 | 1,868895 | 3.117,8 tok/s |

**Entscheidungen.** **IQ3_S V2 wird verworfen:** bei identischer Platzierung kein Durchsatzvorteil (335,5 gegen 335,1 gewichtet bei gleichem Chunk und Geräteexperten; 290,5 gegen 280,3–290,0 mit Host) und messbar schlechtere Qualität (+1,54 % gesamt, +0,79 % Code). Der zusätzliche VRAM-Freiraum (1,55 gegen 0,33 GiB) wiegt das nicht auf. **IQ4_XS V2 bleibt das Produktionsmodell.** Der Stock-Qwen4-IQ4_XS liegt 1,2 % besser in der Perplexity und bleibt die Qualitätsreferenz, ist aber wegen Zensur und fehlendem Heretic-Adapter kein Produktionskandidat. Die Platzierung ändert die Perplexity **nicht in der sechsten Dezimalstelle** — der Gerätepfad ist numerisch derselbe Rechenweg.

### P5 · Engpass im Fork — untersucht, keine Codeänderung übernommen

- **Proposal ist nicht der Engpass.** 1,25–1,35 ms je Runde und Breite, 11–13 % der Rundenzeit. Selbst eine Halbierung bringt rechnerisch höchstens 5–6 % und würde die Zielmarke nicht tragen. Verify, Transfers und Commit dominieren; eine Kernel-Änderung an der Proposal-Kette ist damit nicht gerechtfertigt.
- **Der Gerätepfad verliert beim Kaltprefill** (65K −22,5 %, 200K −34 %). Ursache nicht isoliert: der Workspace schrumpft von 4.350 auf 1.276 MiB, die Reserve auf 0,23 GiB, und die Vision muss geräte-resident bleiben; Paging-Meldungen gab es keine, und die Serverlogs zeigen für denselben Prompt identische Antworten. Da der Gerätepfad nur opt-in ist und der Hybridpfad bereits den schnellsten gemessenen Prefill hat, wurde **kein Prefill-Kernel umgeschrieben**. Der konkrete nächste Schritt ist benannt: die Route für breite Prefill-Aufrufe auf geräte-residenten IQ4_XS-Bänken (Tiling/Workspace-Reserve) mit numerischem Orakel und anschließendem A/B — nicht als pauschaler Rewrite.
- **Profilierung bleibt eingeschränkt:** der WDDM-Host liefert weiterhin keine CUDA-Kerndaten an Nsight Systems (dokumentiert in `docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md`). Die Attribution stützt sich daher auf die In-Process-Zeiten (`draft_seconds`, Runden, pro Klasse getrennte Requestlogs) und die gemessenen End-to-End-Paare.

### P6 · Qualifikation des Finalisten — bestanden

Satz `code`, `json`, `reason`, `long65`, `niah128`, `vision`, `long200k`, `code2` plus Tool-Replay, je Arm eine Sitzung:

| Nachweis | Vorgabe (Default: Host, Cache 13.000) | Geräteprofil (opt-in) |
|---|---|---|
| Gewichteter Durchsatz | 288,8 tok/s | 339,1 tok/s |
| Text/JSON/Reasoning | 317,8 / 384,2 / 305,7 tok/s | 359,9 / 448,5 / 351,9 tok/s |
| Langkontext | 65K: 214,4 tok/s, TTFT 7,76 s; 130K-Retrieval korrekt (`ORCHID=493817; COLOR=COBALT`) | 65K: 246,9 tok/s, TTFT 9,95 s; 130K-Retrieval korrekt |
| Vision | `2；3；五角星` (zwei rote links, drei rechts, neuer gelber Stern) | identisch |
| 204.800 Kontext | 200.000 Prompt- + 4.800 Ausgabetokens = 204.800 akzeptiert; ein `max_tokens` über dem Restbudget (5.000 oder 16.384) wird **geklemmt** (4.801 Tokens, `finish_reason: length`, HTTP 200, `total_tokens` 204.801) statt abgelehnt | identisch, gleicher Antwort-Hash |
| Antwortgleichheit | Greedy-Hashes für alle acht Fälle gleich zu jedem anderen Arm dieses Tages | identisch, inklusive 200K |
| Tool-Aufrufe/Streaming | `scored_replay` 2/2 korrekt, vollständige Tool-Argumente, `finish_reason` sauber | 2/2 |
| Prefix-Cache | 48.596 von 48.645 Tokens (99,9 %) im Folgeturn; 97,5 % im Werkzeugloop des Agenten | gleich |
| Engine-Recoveries / OOM / Hänger | 0 | 0 |
| Numerik | Perplexity und Greedy-Token identisch zur Host-Platzierung | identisch |
| Realtests | `ninfer_qwen4_exp_generate_real` und `…_dflash2_contracts_real` bestanden (Host und Gerät); `slice_real`, `engine_real`, `long_context_real` benötigen einen Slice bzw. das Flash-Next-Artefakt und werden übersprungen — außerhalb des Umfangs dieses Artefakts | dito |

**Realer Agentenauftrag (TaskQ, unabhängiger Prüfer, 420-s-Budget je Arm) – korrigierte, instanzgetrennte Auswertung.** Die wiederverwendeten JSONL-Pfade enthielten mehrere Serverinstanzen; die frühere Aggregation (245,9/304,9 tok/s) vermischte historische Läufe. Nur request_done der jeweils passenden server_instance_id werden gezählt. Alle vier Agentenläufe erreichten das Zeitlimit und die agenteneigenen Tests schlugen fehl; nur Hybrid 1 bestand den externen Prüfer vollständig.

| Lauf | Requests | Ausgabetokens | Gewichtet tok/s | Externe Abnahme |
|---|---:|---:|---:|---:|
| Hybrid 1 | 35 | 72,161 | 268.04 | 12/12 |
| Hybrid 2 | 60 | 81,395 | 253.13 | 0/12 |
| Device 1 | 33 | 115,560 | 295.23 | 1/12 |
| Device 2 | 55 | 60,084 | 325.54 | 0/12 |

Die Durchsatzwerte sind deskriptive Einzelsitzungen mit unterschiedlicher Arbeit, keine kontrollierte End-to-End-Beschleunigung und kein Qualitätsnachweis. Die deterministischen Tests und Perplexity sprechen gegen einen numerischen Platzierungseffekt, nicht gegen mögliche Unterschiede in realen Agentenaufträgen. Beleg: profiles/bench/qwen4-v0114/taskq/instance-audit.json; die lokalen Runner verwenden künftig frische Ergebnisverzeichnisse.

**Kontextgrenze – Quellcodeprüfung:** effective_output_capacity in src/runtime/engine/effective_thinking_budget.h definiert explizit min(requested, max_context - prompt_tokens + 1). Der letzte ausgegebene Token muss nicht erneut als Kontextposition verarbeitet werden. tests/test_effective_thinking_budget.cpp::test_output_capacity prüft diesen Vertrag einschließlich eines vollständig gefüllten Prompts. Das beobachtete HTTP-200-Clamping auf 204.801 Usage-Tokens ist damit vereinbartes Engine-Verhalten, kein nachgewiesener Speicherüberlauf. Die API-Zählung ist von der Zahl tatsächlich verarbeiteter Kontextpositionen zu unterscheiden; kein familienübergreifender Semantikwechsel ohne eigene Spezifikation.

**Prefill-Nachtrag:** Der 200K-Aufruf aus campaign4 verwendete bei Host und Device 64.512 wiederverwendete Tokens (32,3 %). Die 7,66/5,06 k tok/s beziehen sich auf die neu verarbeiteten 135.488 Tokens. Nur 65K und der separate 128K-Aufruf hatten null wiederverwendete Prompttokens. Die 200K-Zeile ist deshalb kein vollständiger Kaltprefill.


**Stabilität:** rund 60 Serverstarts, kein Absturz, keine Recovery, kein Paging-Abbruch. Kein zeitbasierter Dauertest (Betreiberentscheidung, siehe unten).

**Offen (bewusst):** Ein separater Agentenlauf für einen C++-Mehrdatei-Patch und einer für einen bildgestützten UI-Fix wurden nicht gebaut; die Bildfähigkeit ist über den Bildvergleich und den 200K-plus-Bild-Pfad abgedeckt, nicht über einen Agenten-Patch. Damit ist P0.1 nur teilweise erfuellt.

**Produktionslauncher geprüft (05.12.2026):** qwen4.bat vision hybrid startet mit 168 routed keys, xpert cache 12762 MiB, KV 204.800 int8 mit 32.768 residenten Tokens, 1.015 MiB frei, K6/0,6 und meldet listening auf 8080 (Session logs/qwen4-iq4xs/20261205-174525-640). Über diesen Pfad: Bildantwort 2；3；五角星 korrekt, Tool-Replay 2/2 korrekt, keine Fehler im Startlog. Der Testserver wurde danach beendet; die GPU ist frei.

---

### Nachprüfung: Device-Prefill und öffentliche Startprofile (05.12.2026)

Die beiden neuen INI-Profile in configs/rtx4090-qwen4-iq4xs-{hybrid,device}.ini wurden mit dem unveränderten Serverbuild 9c6ea5565 tatsächlich gestartet. Je Arm ein frischer Server; 128.000 echte Prompttokens ohne Prefix-Treffer, 256 Ausgabetokens, danach Bild/Code und bewertete Tool-Aufgaben. Identischer Modellstand, Seed und Greedy-Parameter.

| Profil | KV-Residenz | Chunk | TTFT 128K | Decode 128K | Gewichtet (Testmix) | Frei nach Start |
|---|---:|---:|---:|---:|---:|---:|
| Hybrid 13.000 | 32.768 | 1.024 | 13,56 s | 238,01 | 291,02 | 1.021,1 MiB |
| Device Referenz | 32.768 | 1.024 | 19,01 s | 295,38 | 370,30 | 262,4 MiB |
| Device KV8K | 8.192 | 1.024 | 19,61 s | 288,16 | 365,05 | 371,2 MiB |
| Device KV8K + Chunk 2.048 | 8.192 | 2.048 | 16,42 s | 276,82 | 365,08 | 267,6 MiB |

Alle vier Arme bestanden die zwei Tool-Replay-Aufgaben; Bild- und Code-Antworthashes stimmen überein. Device KV8K hat 109 MiB mehr Reserve, aber unveränderten Workspace (1.276 MiB) und langsameren Prefill. Der größere Chunk steigert den Workspace auf 1.451 MiB und verbessert die TTFT gegenüber Device um 13,6 %, verliert aber 6,3 % Langkontext-Decode und ändert den Greedy-Antworthash des 128K-Prompts. Deshalb kein Wechsel. Ein abweichender Hash allein beweist keine schlechtere semantische Qualität, verhindert jedoch die numerische Freigabe dieses Kandidaten.

Quellcodebefund: allocate_device_span() (src/models/qwen4_exp/executor.cpp) versucht gruppierte Prefill-Aufrufe erst nach Allokation der KV-, Vision-, State- und Drafter-Ressourcen. Das aktuelle Modell muss dabei mindestens 1 GiB Reserve halten. Der kleine Device-Workspace ist ein plausibler Hinweis auf fehlende breite Spans, aber ohne Messung der tatsächlich gewählten Span-Größe nicht abschließend als Ursache bewiesen. Die Reserve wurde nicht abgesenkt. Nächster gezielter Entwicklungsschritt: Span-Auswahl und Kandidaten-Speicherbedarf instrumentieren, Workspace-Lebenszeiten prüfen und eine numerisch äquivalente Gruppenroute mit unverändertem Reservebudget testen.

**Entscheidung:** Hybrid 13.000 und Device 32K/Chunk 1.024 unverändert lassen. IQ3_S als speichersparende Alternative erhalten. Keine ungeprüfte CUDA-Änderung und keine Stable-Freigabe. Rohdaten: profiles/bench/qwen4-v0114/prefill-followup/; beide CPU-Tests ninfer_effective_thinking_budget_test und ninfer_launch_config_test bestanden.

### P5-Nachtrag: Device-Prefill mit gemeinsamem Vision/Text-Workspace

**Experimentell implementiert und numerisch geprüft; nicht als Standard übernommen.** Der alte Device-Pfad findet vor der Span-Allokation nur 483–550 MiB frei gegenüber der unveränderten Mindestreserve von 1 GiB. Separate gruppierte MoE-Arbeitsbereiche passen nicht. Die neue Opt-in-Route erweitert vier bestehende Aktivierungsflächen und verwendet den vorhandenen 510 MiB Text-Workspace auch für Vision und gruppierte MoE, jeweils zeitlich getrennt; die Bild-Embeddings bleiben separat. 48.693.248 zusätzliche geplante Bytes werden durch 54.165.505 eingesparte Bytes gedeckt. Der 2K-Span ist mit 1K-Chunk tatsächlich aktiv; Workspace 1.271 statt 1.276 MiB.

- Kalter 128K-Prompt: Mittel 19,457 → 16,643 s TTFT (−14,46 %; zwei Paare). Gemischter Decode 364,13 → 345,94 tok/s (−4,99 %); feste Prompts −5,81 %. Der Decode-Nachteil ist noch nicht erklärt.
- Kalter 200K-Prompt: 33,408 → 27,685 s TTFT (−17,13 %; ein Paar), Langkontext-Decode 265,50 → 265,62 tok/s, feste Prompts −0,16 %; kein Prefix-Cache-Treffer.
- Identische feste Antworten, Vision korrekt, 12/12 Tool-Aufgaben. Neuer Realmodelltest erzwingt die 2K-Route und vergleicht BF16-Logits und acht Greedy-Folgetokens mit 1K-Einzelaufrufen: bit-identisch. Gewöhnlicher Hybrid-DFlash2-Vertragstest sowie Kontextbudget- und Launch-Config-Tests bestanden.

Opt-in via NINFER_QWEN4_DEVICE_VISION_SPAN=1; nur geeignete Single-GPU/Single-Sequence-Modelle mit residentem Vision-Encoder. Die ursprüngliche Route und Sicherheitsreserve bleiben unverändert. **Vor einer Standardfreigabe sind weitere gepaarte Decode- und Prefix-/Media-Grenztests nötig.** Keine Stable-Freigabe, kein Dauertest. Belege: [Device-Prefill-Experiment](docs/performance/rtx4090-qwen4-device-prefill-2026-12-05.md); lokale Rohdaten unter profiles/bench/qwen4-v0114/span-experiment/.

## P0 · Vergleich und Qualitätsabnahme festlegen — Messgerüst steht

1. **Eine wiederholbare Coding-Sitzung einfrieren.** Mindestens einen Python-Bugfix, einen C++-Patch über mehrere Dateien, einen Refactor mit unveränderten Tests und einen bildgestützten UI-Fix aufnehmen. Für jeden Fall Startrevision, Prompt, erlaubte Tools, Bild, Zeit- und Tokenbudget sowie unabhängige Abnahmetests festlegen. Jede Wiederholung mit frischer Arbeitskopie starten. Einen langen Folgeturn mit Tool-Ergebnissen und wiederverwendbarem Präfix einschließen. Der vorhandene [Agentic-A/B-Replay](bench/agentic_ab/README.md) liefert vergleichbare Servermetriken für identische Turns. Ein separater, geschlossener Agentenlauf liefert den Patch und sein Testergebnis.
2. **Gleiches Arbeitsvolumen herstellen.** Für den schnellen Screen kurze Turns und 8K Eingabetokens verwenden. Finalisten zusätzlich bei 32K, 128K und bis zu 200K prüfen, jeweils mit Platz für die geplante Ausgabe. Für die reine Decode-Messung dieselbe Zahl tatsächlich erzeugter Tokens verwenden. Für die Coding-Aufgabe natürliche Stopps und das reguläre Ausgabelimit beibehalten. Kalten Erstprompt und warmen Folgeturn getrennt ausweisen.
3. **Zwei Qualitätsprüfungen durchführen.** Bei Greedy-Decoding Token-IDs für Text, Tool-Argumente und einen Bildprompt vergleichen, einschließlich erster Ausgabe nach Prefill und Fortsetzung nach verworfenem Draft. Dafür den [DFlash2-Realmodelltest](tests/models/qwen4_exp/test_dflash2_contracts_real.cpp) mit explizitem Artefakt und Engram ausführen und einen Skip als offen werten. Im normalen Sampling beide Arme mit identischen Seeds, Template, Reasoning-Effort und Budgets prüfen. Pro Aufgabe pass@1, Build, Tests, Tool-Schema, Abbrüche und `finish_reason` erfassen. Bei einer neu fehlgeschlagenen Aufgabe oder ungeklärter Greedy-Abweichung die Freigabe stoppen.
4. **Geschwindigkeit paarweise bewerten.** Auf derselben freien GPU Warm-up verwerfen und die Reihenfolge A/B, B/A wechseln. Treiber, Build, VRAM-Budget, Takt, Sampling und Cache-Zustand protokollieren. Primär die Wandzeit bis zum bestandenen Patch messen. Ergänzend TTFT, Prefill-tok/s, bestätigte Decode-tok/s und Zeit zwischen Stream-Ausgaben ausweisen. Fehlversuche und Timeouts mit ihrem Budget mitzählen. Für Finalisten mehrere unabhängige Paare je Lastklasse messen und Median, Streuung sowie schlechtesten Fall berichten. Bei unklarer Richtung bleibt der aktuelle Launcher Referenz.

## P1 · GPU-Speicher zwischen Experten und Kontext aufteilen — [x] abgeschlossen (05.12.2026)

**Ergebnis (siehe [Messkampagne P1](#p1--gpu-speicher-zwischen-experten-und-kontext--abgeschlossen)):** 13.000 MiB angefordert ergeben 12.762 MiB effektiv und +4,17 % gewichteten Durchsatz bei 21 % weniger Transfer; 14.000 und 16.000 ergeben denselben effektiven Cache, also endet die Größenreihe dort. KV-Residenz 65.536/131.072/`all` war neutral oder schlechter (−0,1 % bis −2,2 %). Geräteexperten liefern +23,6 %, kosten aber 22–34 % Kaltprefill und lassen 0,23 GiB frei; sie bleiben deshalb ein wählbares Profil. **Übernommen: `--expert-cache-mib 13000`.** Belege: `profiles/bench/qwen4-v0114/campaign1/`.

**Ursprünglicher Versuch (zur Nachvollziehbarkeit):** Auf dem Hybridprofil die angeforderten 12.000 MiB Expertencache mit einer größeren, laut Speicherplan tragfähigen Einstellung vergleichen. DFlash2 K6, Vision, KV-Residenz und DMA-Anteil bleiben für dieses Paar fest. Zuerst dieselben Coding-Turns bei 64–96K und 96–128K wiedergeben: Dort lagen der größte und der kleinste beobachtete Hybridvorsprung. Entscheidend ist, ob der zusätzliche VRAM bei bereits 95,16 % Cache-Treffern die Transfermenge und die Zeit bis zum bestandenen Patch weiter senkt. Median-TTFT und VRAM-Reserve mit ausweisen.

| Reihenfolge | Jeweils eine Änderung | Entscheidung |
|---|---|---|
| 1 | Den größeren Cache gegen den Hybrid-Ausgangswert messen. Effektiv gewährten Cache aus dem Startlog ablesen. | Nur weiter erhöhen, solange weniger Transfers die Aufgabenzeit verkürzen und unter WDDM Reserve bleibt. Bei Paging, Startfehler oder Stillstand den letzten tragfähigen Punkt dokumentieren. |
| 2 | Bei Langkontext denselben Expertencache halten und `--kv-resident 32768` gegen eine größere tragfähige Grenze bzw. `all` vergleichen. | Zeit für KV-Transfers, TTFT und Decode jenseits der Residenzgrenze prüfen. Falls der Runtime-Plan dafür Expertencache abzieht, den tatsächlichen Tausch in MiB mitberichten. |
| 3 | Vollständige Geräteexperten nur bei passendem Speicherplan mit identischem KV, Kontextlimit und Vision versuchen. Textbetrieb separat als Diagnose messen. | Nur ein bei 200K und mit Bild erfolgreich ausgeführter Kandidat kann das volle Launcherprofil ersetzen. Ein Gewinn bei kleinerem Kontext kann ein entsprechend begrenztes Profil begründen. |

### Erster ausführbarer Vergleich

Arm A fordert 12.000 MiB an. **13.000 MiB sind der vorgeschlagene erste Kandidat** für B, sofern der Speicherplan Reserve lässt. Bei identischer effektiver Zuteilung endet der Größenvergleich an dieser Stelle. Falls B bei der vorgesehenen Bild- oder Kontextlast ins Paging gerät, A als Referenz behalten und den Versuch mit größerem residentem KV separat bewerten.

**Nach dem Lauf:** Kein Paging, Bild- und 200K-Last in beiden Armen bestanden. Die Entscheidung oben gilt; dieser Abschnitt bleibt als Reproduktionsanleitung für weitere Karten erhalten.

Für beide Arme können die Argumente des dokumentierten Hybridstarts wiederverwendet werden. Das folgende PowerShell-Beispiel startet **einen** Arm aus dem Repo-Stamm auf Port 8081 und legt einen neuen Ergebnisordner an. Für B nur den neuen Wert von `--expert-cache-mib` übergeben (Beispiel unter der Funktion). Beide Server nacheinander auf der freien GPU ausführen. Die gespeicherten Argumente enthalten lokale Modellpfade und die Auswahl der zugehörigen Engram-Tabelle. Auf einem anderen Rechner die dort erzeugte Hybrid-`launch.json` verwenden.

```powershell
$launch = Get-Content 'logs/qwen4-iq4xs/20261205-143733-438/launch.json' -Raw | ConvertFrom-Json
function Start-QwenArm {
    param([string]$Name, [hashtable]$Set = @{}, [string[]]$Drop = @(),
          [string[]]$Flags = @(), [string]$Model = $launch.arguments[0])
    $dir = Join-Path (Get-Location) ("profiles/bench/qwen4-{0}-{1}" -f $Name, [guid]::NewGuid())
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    $values = [Collections.Generic.List[string]]::new()
    $values.AddRange([string[]]$launch.arguments)
    $values[0] = (Resolve-Path $Model).Path
    foreach ($flag in $Drop) {
        $idx = $values.IndexOf($flag)
        if ($idx -lt 0) { throw "Fehlendes Argument: $flag" }
        $values.RemoveAt($idx)
        if ($idx -lt $values.Count -and !$values[$idx].StartsWith('--')) { $values.RemoveAt($idx) }
    }
    $Set['--port'] = '8081'
    $Set['--request-log-jsonl'] = Join-Path $dir 'requests.jsonl'
    foreach ($key in $Set.Keys) {
        $idx = $values.IndexOf($key)
        if ($idx -ge 0) { $values[$idx + 1] = [string]$Set[$key] }
        else { $values.Add($key); $values.Add([string]$Set[$key]) }
    }
    foreach ($flag in $Flags) { $values.Add($flag) }
    $serverArgs = $values.ToArray()
    & $launch.executable --version
    & $launch.executable @serverArgs 2>&1 | Tee-Object -FilePath (Join-Path $dir 'console.log')
}
Start-QwenArm baseline
# Später separat: Start-QwenArm cache13 @{'--expert-cache-mib'=13000}
```

In einer zweiten PowerShell lässt sich jeder Arm zunächst mit derselben kleinen Tool-Aufgabe prüfen. Der Client setzt Greedy-Sampling und liefert den funktionalen Status je Aufgabe in `scores.jsonl`. Für den eigentlichen Cachevergleich anschließend dieselben langen Turns und denselben Agentenauftrag in beiden Armen ausführen. [Bewerteter Replay](bench/agentic_ab/scored_replay.py)

```powershell
$scoreDir = "profiles/bench/qwen4-score-$([guid]::NewGuid())"
py -3.11 bench/agentic_ab/scored_replay.py --port 8081 --model-id qwen4-35b-a3b --task read --task mixed --seed 42 --out $scoreDir
```

### Welche Turns den Unterschied erklären

| Fester Eingabefall | Ausführung in A und B | Fragestellung |
|---|---|---|
| Erster Repo-Auftrag, 8K | Gleiche Dateien und Instruktionen, nach identischem Warm-up mit eigenständigem Präfix. | Was kosten Prefill und erste Ausgabe bei kaltem Aufgabenpräfix? |
| Tool-Fortsetzung, 64–96K | Identischen Chatverlauf vorladen, denselben Testfehler als Tool-Ergebnis anhängen, genau einen weiteren Edit anfordern. | Gewinnt die häufige Fortsetzung durch weniger Expertentransfers? Bleibt der wiederverwendete Präfix gleich lang? |
| Unabhängiger Auftrag, 96–128K | Anderes festes Repo-Präfix, gleiche Ausgabevorgabe wie im ersten Arm. | Hält der Gewinn in der Kontextklasse mit dem kleinsten beobachteten Hybridvorsprung? |
| Fortsetzung, 128–160K | Gleiches Präfix mit einem neuen Diff erweitern. Zeit bis zum ersten Tool-Aufruf und bis zum vollständigen Tool-Argument messen. | Entsteht die Verzögerung vor der ersten Ausgabe oder während der Generierung des Aufrufs? |
| Obergrenze und Vision | Beim Finalisten langen Text und einen echten Bildturn ausführen. Vorab Text-, Bild- und Ausgabebudget gegen 204.800 Tokens prüfen. | Passt der tatsächlich zugesagte Arbeitsfall einschließlich Bild und Workspace? Bleibt der Server für die anschließende Textfortsetzung nutzbar? |

Für einen ersten Hinweis genügt ein Paar in den zwei mittleren Messbereichen 64–96K und 96–128K. Für die Auswahl eines Standards denselben Kandidaten mit umgekehrter Startreihenfolge und unabhängigen Aufträgen bestätigen. Die einzelnen Paare bleiben im Bericht sichtbar. Eine neue Kombination aus Cache und KV nur testen, wenn die vorherigen Einzelversuche einen konkreten Zielkonflikt zeigen.

## P2 · DFlash2 nach Zeit pro bestätigtem Token einstellen — [x] abgeschlossen (05.12.2026)

**Ergebnis (siehe [Messkampagne P2](#p2--dflash2-nach-zeit-pro-bestätigtem-token--abgeschlossen)):** K2 241,2 · K3 270,2 · K4 275,2 · K5 284,3 · K6 285,6–287,6 · K7 285,8 gewichtete tok/s; min-p 0,0/0,5/0,7 bei K4 schlechter als 0,6; adaptiv 256,2 (−10,3 %); ohne Spekulation 145,7. **K6/0,6 bleibt, keine Controller- oder Kerneländerung.**

**Befund am IQ4_XS V2:** 58.793 akzeptierte von 210.504 erzeugten Draft-Tokens, also 27,93 % in 35.084 Runden. Genau sechs Vorschläge je Runde wurden gezählt. Das Positionsprofil beschreibt, bis wohin ein akzeptierter Präfix reicht.

| Draft-Position | K1 | K2 | K3 | K4 | K5 | K6 |
|---|---:|---:|---:|---:|---:|---:|
| Akzeptiert | 23.364 | 13.826 | 8.700 | 5.799 | 4.070 | 3.034 |
| Anteil aller Runden | 66,59 % | 39,41 % | 24,80 % | 16,53 % | 11,60 % | 8,65 % |

Die letzten zwei Positionen lieferten zusammen 7.104 akzeptierte Tokens. Wenn K5 schon akzeptiert war, erreichte dieselbe Runde in 74,5 % der Fälle auch K6. Ein Abschneiden bei K4 würde im aufgezeichneten Verlauf 0,202 akzeptierte Tokens je Runde entfernen; die tatsächliche nächste Runde und die Verify-Kosten ändern sich dabei. Das Log enthält 39,73 s Proposal-Gerätezeit, etwa 1,13 ms/Runde oder 10,7 % der Decode-Sekunden. Selbst eine idealisierte Halbierung dieser Zeit ergäbe bei gleicher Arbeit und vollständig verkürztem kritischem Pfad nur rund 5,6 % mehr Durchsatz. Die verbleibende Zeit umfasst Verify, Transfers, Commit und Hostarbeit.

**Screen ohne Kreuzprodukt.** Zuerst K2, K4, K6, K7 jeweils mit 0,6 auf (a) kurzem Tool-Aufruf, (b) strukturiertem JSON ohne Tool, (c) langem Code-Edit und (d) Reasoning mit abschließendem Edit. Gleiche Prompts, Seeds, Grammatik und Ausgabebudgets je Paar. K3 und K5 schließen die Lücken mit demselben kurzen Screen; nur die besten zwei Breiten gehen in reale Aufgaben. Beim besseren K anschließend 0,0 (keine Konfidenzkürzung), 0,5 und 0,7 gegen 0,6. Der Executor erzeugt den maskierten Block **vor** der Konfidenzprüfung. Eine höhere Schwelle kann die Verifikation verkürzen, spart aber die bereits ausgeführte Proposal-Rechnung nicht. Kürzere tatsächlich erzeugte Fenster über die gewählte Rundenbreite testen. [Qwen4-Executor](src/models/qwen4_exp/executor.cpp)

```powershell
# Beispiele für einzelne Arme; nach jedem Start die Clients ausführen und den Arm beenden.
Start-QwenArm k3 @{'--draft-tokens'=3; '--draft-min-p'='0.6'}
Start-QwenArm k5p7 @{'--draft-tokens'=5; '--draft-min-p'='0.7'}
Start-QwenArm adaptive7 @{'--draft-tokens'=7} -Flags '--adaptive-mtp'
Start-QwenArm mtp2 @{'--spec'='mtp'; '--draft-tokens'=2; '--draft-min-p'='0.5'}
Start-QwenArm plain @{'--spec'='none'} -Drop '--draft-tokens','--draft-min-p'
```

**Adaptive Breite ist implementiert.** Der Qwen4-Core wählt bei einem Request mit dem vorhandenen `MtpAdaptiveBatchController` die Breite aus Überlebenswahrscheinlichkeit und gemessenen Rundenkosten nach Kontextbucket. Für seltene Breiten arbeitet er zunächst mit relativen Kosten. Bereits vorhanden sind auch CUDA-Events für Proposal und eine separate Verify-Zeitmessung per `NINFER_DFLASH2_ROUND_TIMING=1` (Log `dflash2-verify width=… ms=…`). Dieses Opt-in nur im isolierten Diagnosearm setzen und vor dem Leistungsnachweis wieder entfernen. Bei systematisch falscher Breitenwahl zuerst beobachtete und geschätzte Kosten je Breite gegenüberstellen. Nur dann lokale Kosteninitialisierung oder gelegentliche schmale Proberunden entwickeln. Kurz vor dem Ausgabelimit ungenutzte Draftpositionen separat zählen. Ziel ist eine kürzere Runde pro bestätigtem Token ohne Änderung der Zielmodellverifikation. [Controller](src/runtime/contract/mtp_adaptive.h) · [Qwen4-Anbindung](src/runtime/engine/qwen4_exp_core.cpp)

Pro Runde Vorschlagszeit, Verify-Zeit, akzeptierte Vorschläge, bestätigte Tokens und gesamte Rundenzeit erfassen. Maßgeblich ist die Summe der Rundenzeiten geteilt durch die Summe der bestätigten Tokens. Ein breiterer Draft lohnt sich, wenn seine zusätzlichen Treffer die Mehrarbeit ausgleichen. Adaptive Breite erst untersuchen, wenn verschiedene Aufgaben reproduzierbar unterschiedliche feste Breiten bevorzugen. Der frühere IQ3_S-Test sah mit adaptiver Breite 2–3 % weniger Durchsatz als beim besten festen K. [4090-Vergleich, Abschnitte 4–5](docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md)

## P3 · Arbeitsplatzprofil unter Windows — [x] abgeschlossen (05.12.2026)

**Ergebnis (siehe [Messkampagne P3](#p3--ryzen--und-runtime-optimierung--abgeschlossen)):** 8/12/16/24 Expertenthreads 283,2/282,6/280,3/281,9 (innerhalb der Streuung); Chunk 512 +0,5 %, 2.048 −19,0 %, 4.096 −16,5 %; ohne CUDA-Graphen −23,4 %. **Vorgaben bleiben: 16 Threads, Chunk 1.024, Graphen an.** CCD-Affinität bleibt ohne Laufzeitoption und ohne messbaren Hebel offen. Afterburner-Kalibrierung unverändert abgeschlossen.

Windows meldet einen Ryzen 9 9950X3D mit 16 physischen Kernen / 32 logischen CPUs und zwei 32-GiB-DIMMs mit konfiguriertem Wert 6000. Für die Session meldet das Startlog 16 gepinnte Expertenthreads und `avx512-vnni`. Die aktiven Afterburner-Einstellungen sind eine vom Betreiber angegebene Messbedingung. Die 510 MHz, 39,62 °C und das Limit von 450 W in `launch.json` sind eine Startaufnahme; daraus lässt sich kein Lasttakt ableiten.

| Versuch nach dem Speicherscreen | Ausführung und Messgröße | Wann weiterarbeiten? |
|---|---|---|
| 8 / 12 / 16 / 24 Expertenthreads | Je ein gleicher kurzer Tool-Turn und langer Edit; 16 ist die Referenz. CPU-Routen pro Sekunde, Verify-Latenz, Host-Wartezeit, Takt, Kontextwechsel und belegten RAM messen. Bei 24 bleiben im bestehenden Pool die Threads oberhalb der 16 physischen Kerne ungepinnt. | Weiter zum CCD-Vergleich, wenn CPU-Arbeit wiederholt die letzte GPU-Kopie überdauert oder weniger Threads die Aufgabenzeit verkürzen. |
| CCD-Affinität / Speicherlatenz | Mit Windows-Topologie (`GetLogicalProcessorInformationEx`, L3-Gruppen, Kerne und SMT-Geschwister) die tatsächlichen IDs bestimmen. Bei acht Threads V-Cache-CCD, zweites CCD und unbeschränkte Referenz vergleichen. Mit WPR/WPA Threadplatzierung und Migration im Expertenfenster prüfen. Gleiche Missfolge für warme und größere als L3 dimensionierte GGUF-Zeilen; ns pro Ergebnis und Bandbreite neben CPU-Wartezeit messen. | Windows enumeriert im aktuellen Pool Systemkerne; `SetThreadAffinityMask` prüft den Rückgabewert nicht. Eine Prozessmaske allein belegt keine Workerplatzierung. Bei nicht nachweisbarer Bindung den Arm offenlassen. Generischer Entwicklungskandidat wäre eine maske-/topologiebewusste Aufzählung mit geprüftem Pinning. [CPU-Pool](src/core/cpu_spin_pool.cpp) |
| AVX512-VNNI und PCIe | Der x86-Pfad verwendet AVX512VL/VNNI auf 256-Bit-Vektoren. Zuerst Expertentest und reale CPU-Laufzeit heranziehen. Bei transferlimitierten Runden tatsächliche Linkgeneration/-breite unter Last, kopierte Bytes, Dauer und überdeckten Anteil erfassen. Unter Windows Commit, Working Set, verfügbaren RAM und Hard Faults beobachten, besonders mit gepinnten Experten, KV und RAM-Engram. | CPU-Backend oder Staging erst ändern, wenn die betreffende Stufe exponierte Wartezeit verursacht. Expertenbytes pro Token sind keine PCIe-Bandbreite. Gepinnten Speicher nur innerhalb des gemessenen Hostbudgets erhöhen. [SIMD-Route](src/ops/moe_experts/gguf_expert_cpu_avx512_vnni.cpp) |
| KV-Residenz | Am gewählten Expertencache 32.768 gegen 65.536 residente Tokens, erst beim Finalisten ggf. `all`. Gebundene MiB, KV-Transferzeit und freie Reserve auf derselben langen Fortsetzung messen. | Einen Kapazitätsgewinn nur bei tatsächlichem 200K-Prompt plus Bildprüfung freigeben. |
| Prefill 512 / 1.024 / 2.048 / 4.096 | Je ein kalter längerer Prompt und ein warmer Folgeturn, zuerst ohne weitere Änderungen. Startup-Workspace, TTFT, neue Prompttokens/s und nachfolgenden Decode erfassen. | Bei historischem IQ3_S-200K-Screen stieg Prefill von 7,97k auf 8,64k tok/s (1.024 → 4.096), Decode fiel von 261,6 auf 227,3. Nur eine bessere gemischte Aufgabenzeit rechtfertigt den Default. [Messung §7b](docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md) |
| CUDA Graphs | Gleiche K-Breite und gleiches Placement mit `--cuda-graph` / `--no-cuda-graph`. Capturezeit, tatsächlich wiedergegebene Proposal-/Verify-Pfade, erste und warme Runden, Workspace und Abbruch/Fortsetzung prüfen. | „Graphs ready“ belegt Ressourcen beim Start. Im Executor gelten u. a. `host_free`, Single-Sequence und Verify-Breitenlimits. Nur den häufigen, nachweislich eager ausgeführten Pfad für eine neue Capture-Route erwägen. [Graph-Auswahl](src/models/qwen4_exp/executor.cpp) |

```powershell
# Auswahlsyntax für einzelne Versuche mit Start-QwenArm
Start-QwenArm cpu12 @{'--expert-cpu-threads'=12}
Start-QwenArm kv64 @{'--kv-resident'=65536}
Start-QwenArm chunk512 @{'--prefill-chunk'=512}
Start-QwenArm eager -Drop '--cuda-graph' -Flags '--no-cuda-graph'
```

### [x] Kalibrierung bei aktivem Afterburner — abgeschlossen (05.12.2026)

**Entscheidung: Individuelles Profil verworfen; eingebautes SM89-Profil bleibt Standard. Nicht erneut kalibrieren, solange Build, Hardware und Betriebszustand nicht wesentlich geändert wurden.** Dieser Teil von P3 ist erledigt; die übrigen P3-Arbeiten bleiben offen.

- Kalibrierungsprogramm neu gebaut (`rtx4090-v0.1.13-4-g98107e1a7`), zwölf relevante GGUF-Routenschlüssel gemessen; drei unterscheiden sich vom eingebauten Profil. Route-Katalog `ab25a12fc10d1704`.
- Kontrollierter Serververgleich A–B–B–A mit demselben lokalen Serverbuild `9c6ea5565`, IQ4_XS V2, Hybrid auto, K6/0,6, INT8 und unveränderten restlichen Launch-Argumenten. A: eingebautes Profil; B: explizite lokale Datei. Beide Profilquellen im Startlog bestätigt.
- Drei feste Greedy-Prompts (Code, JSON, 65.130 tatsächliche Eingabetokens), Warm-up ausgeschlossen, plus zwei funktional bewertete Tool-Aufgaben je Arm. Jeweils identische Seeds und Budgets.

| Durchlauf | Profil | Feste Prompts (tok/s) | Tool-Replay (tok/s) |
|---|---|---:|---:|
| A1 | Eingebaut | 301,59 | 270,07 |
| B1 | Kalibriert | 289,83 | 257,80 |
| B2 | Kalibriert | 299,34 | 273,36 |
| A2 | Eingebaut | 314,61 | 290,26 |
| Gepoolt A | Eingebaut | 307,96 | 279,80 |
| Gepoolt B | Kalibriert | 294,51 | 265,35 |
| Änderung B/A | | −4,37 % | −5,16 % |

Alle 8/8 Tool-Aufgaben bestanden, alle festen Antworten hash-identisch. Beide gepaarten Durchsatzvergleiche sprechen gegen B. Die gemessenen isolierten Kernelgewinne gegenüber kompilierten Fallbacks rechtfertigen daher keine Übernahme gegenüber dem bereits optimierten eingebauten Profil.

Telemetrie unter Last: Median GPU-Takt je Lauf 2.670–2.685 MHz, Speicher 10.501 MHz, Temperatur maximal 64,21 °C (A) bzw. 63,27 °C (B). Treiber meldete 450 W Power-Limit, obwohl Afterburner 110 %, Core +98 MHz, Memory +1003 MHz und 85 °C anzeigte. Die Wirksamkeit der angezeigten OC-Offsets wurde nicht unabhängig nachgewiesen; kein Stock-gegen-OC-Vergleich. Kein Nachweis für 200K oder tatsächliche Vision, kein Langzeitlauf. Die historischen 252,15 tok/s der realen Coding-Sitzung sind keine direkte Vergleichszelle dieses kurzen Greedy-Replays.

**Belege (lokal):** `profiles/bench/afterburner-20261205/oc-qwen4.json`, `gpu-calibration.csv`, `ab_driver.py` und `ab-test/comparison-summary.json` mit Rohlogs für A1/B1/B2/A2. Produktiver Launcher unverändert; Testserver beendet. Taktabhängige automatische Profilwahl im öffentlichen Repo zurückgestellt. Telemetrie für die verbleibenden Arbeitspakete weiterhin erfassen.

<details>
<summary>Ursprüngliches Kalibrierungsverfahren (nur Referenz, nicht erneut ausführen)</summary>


Die Baseline lud **168 eingebaute SM89-Routenschlüssel**. `--device-profile off` wählt kompilierte Fallbacks. Für einen fairen Vergleich deshalb A mit `auto` und explizitem, bisher unbenutztem Profilpfad starten (eingebaute Tabelle im Log prüfen). B bekommt bei unverändertem Afterburner-Zustand eine getrennte lokal gemessene Datei. Zuerst einen für dieses Artefakt relevanten Schlüssel testen. Die Kalibrierformen erfassen die Qwen4-Geometrie nur teilweise. Eine geänderte Route muss beim realen Verify-Korpus wirken. [Geräteprofile und Priorität der Quellen](docs/device-profiles.md)

```powershell
$profileDir = New-Item -ItemType Directory -Path ("profiles/bench/cal-" + [guid]::NewGuid())
$builtin = Join-Path $profileDir.FullName 'builtin-only.json'
$custom = Join-Path $profileDir.FullName 'local.json'
# Kalibrierung bei freier GPU, vor den Inferenzarmen
& ./build-rtx4090/apps/ninfer-calibrate.exe --device 0 --only gguf_moe_columns/iq4_xs/whole --out $custom --detail
Start-QwenArm builtin @{'--device-profile-path'=$builtin}
Start-QwenArm calibrated @{'--device-profile-path'=$custom}
```

In einer zweiten Konsole vom Warm-up bis zum letzten Turn protokollieren (Abschluss mit Strg+C). Zeitstempel mit dem Requestlog verbinden. Prefill, Decode, Leerlauf und thermisch eingeschwungenen Zustand getrennt auswerten. SM-/Speichertakt, Leistungsaufnahme/-limit, Temperatur und Anteil der Samples mit aktiver Power- oder Temperaturbegrenzung berichten. Auch der PCIe-Link kann im Leerlauf herunterschalten.

```powershell
$telemetry = "profiles/bench/gpu-$([guid]::NewGuid()).csv"
nvidia-smi --query-gpu=timestamp,clocks.gr,clocks.mem,power.draw,power.limit,temperature.gpu,utilization.gpu,memory.used,pcie.link.gen.current,pcie.link.width.current,clocks_event_reasons.sw_power_cap,clocks_event_reasons.hw_thermal_slowdown,clocks_event_reasons.sw_thermal_slowdown --format=csv -lms 500 -f $telemetry
```

**Entscheidung für das öffentliche Repo:** Takt-/Leistungsmetadaten als optionale Provenienz einer Kalibrierung sind sinnvoll, wenn zwei stabil gemessene Betriebszustände bei identischem Build reproduzierbar verschiedene Routengewinner liefern. Einlesen fehlender Sensoren und bestehender Profile muss weiterhin funktionieren. Die vorhandene Profilbindung verwendet Hardwareklasse, SM-Zahl und Routenkatalog. Zunächst den Nutzertest über explizite Profilpfade lösen. Automatische Profilwahl nach Takt erst bei wiederholbarem Vorteil über mehrere Karten untersuchen; flüchtige Boostwerte wären ein instabiler Schlüssel. Afterburner-Einstellungen, lokale Profildatei und CCD-Zuordnung bleiben PC-spezifisch. Der Engine kommt keine Aufgabe zur Änderung von Takten oder Power-Limits zu. [Profilimplementierung](src/runtime/engine/device_profile.cpp)

</details>

## P4 · IQ3_S V2 und Original-Qwen4 gegen IQ4_XS V2 — [x] abgeschlossen (05.12.2026)

**Ergebnis (siehe [Messkampagne P4](#p4--iq3_s-v2-und-original-qwen4-gegen-iq4_xs-v2--abgeschlossen)):** IQ3_S V2 erreicht bei gleicher Platzierung keinen höheren Durchsatz (335,5 gegen 335,1 gewichtet mit Geräteexperten und Chunk 512) und hat schlechtere Perplexity (5,439749 gegen 5,357308 gesamt, 1,890128 gegen 1,875260 Code). **IQ4_XS V2 bleibt; Stock-IQ4_XS bleibt reine Qualitätsreferenz (5,296037).**

Zuerst die beiden Heretic-V2-Modelle bei **identischer Hybridplatzierung** mit gleichem KV, Engram, K6, Vision und Sampling testen. Danach nur IQ3_S V2 von Host auf Device umstellen. So ergeben sich zwei interpretierbare Vergleiche (Gewichtsformat, dann Platzierung) und eine Produktentscheidung „bester IQ3_S gegen besten IQ4_XS“. Frühere 200K-Textzahlen mit IQ3_S gehören zum jeweils dokumentierten Artefakt und Build. Ein Gewinn mit deaktivierter Vision reicht für diese Entscheidung nicht.

```powershell
$iq4 = $launch.arguments[0]
$iq3 = 'models/Qwen4-Heretic-UD-IQ3_S-v2-denseonly-Vision-MTP-DFlash2-Q8_0.ninfer'
$stock = 'models/Qwen4-35B-A3B-UD-IQ4_XS-ninfer-v3.ninfer'
$stockTable = 'models/Qwen4-35B-A3B-ngram-table-IQ4_NL-ninfer-v3.ninfer'
Start-QwenArm iq3host -Model $iq3
Start-QwenArm iq3device -Model $iq3 -Set @{'--expert-residency'='device'} -Drop '--expert-cache-mib','--expert-dma-share'
Start-QwenArm stockText -Model $stock -Set @{'--ngram-table'=$stockTable; '--spec'='none'} -Drop '--draft-tokens','--draft-min-p','--vision','--vision-residency','--vision-max-merged'
```

Für den **Qualitätsvergleich** auch beide Heretic-Modelle mit `--spec none` auf denselben Aufgaben bewerten. Der lokale unveränderte Wavecut-Qwen4-IQ4_XS mit seiner eigenen Tabelle ist eine quantisierte Originalmodell-Referenz. Stock unterstützt MTP; ein fehlender DFlash2- oder Vision-Bestandteil darf die Textreferenz nicht ausschließen. Quality-Gate im normalen Coding-Profil mit gleichen Seeds, Thinking-Budget, Nutzlasten und Tests. Greedy-Gleichheit für zwei Laufzeitrouten desselben Modells prüfen; bei unterschiedlichen Gewichten zählen bestandene Aufgaben, semantisch korrekte Tools, Reasoning-Abschlüsse und objektive Visionantworten. Den kleineren IQ3_S auch bei besserem tok/s verwerfen, wenn er einen zuvor bestandenen Codingfall reproduzierbar verliert.

Ergänzend den bestehenden Quick-Korpus pro Modell mit identischer Textkonfiguration scoren. Code-Domäne und Gesamtergebnis separat ausweisen. Das lokale V1/V2-Protokoll in `work/heretic-v2/README.md` berichtet für IQ4_XS Gesamt-PPL 5,2917 → 5,3573 und Code 1,8684 → 1,8753. Dieser frühere Gewichtsvergleich begründet den Qualitätscheck, beantwortet aber nicht die Frage IQ3_S V2 gegen IQ4_XS V2. [Korpus und Bewertungsmethode](docs/perplexity.md)

```powershell
foreach ($model in @($iq4, $iq3, $stock)) {
    $table = if ($model -eq $stock) { $stockTable } else { $launch.arguments[2] }
    $pplOut = "profiles/bench/ppl-$([IO.Path]::GetFileNameWithoutExtension($model))-$([guid]::NewGuid())"
    & ./build-rtx4090/apps/ninfer-perplexity.exe $model --output $pplOut --ngram-table $table --ngram-residency ram --expert-residency host --expert-cache-mib 12000 --corpus eval/corpora/perplexity-1m/manifest.json --quick --context 4096 --stride 2048 --kv-dtype int8
    if ($LASTEXITCODE) { throw "PPL-Lauf fehlgeschlagen: $model" }
}
```

## P5 · Den gemessenen Engpass im Fork bearbeiten — untersucht, keine Codeänderung übernommen

**Ergebnis (siehe [Messkampagne P5](#p5--engpass-im-fork--untersucht-keine-codeänderung-übernommen)):** Die Proposal-Kette kostet 1,25–1,35 ms je Runde (11–13 % der Rundenzeit) und trägt die Zielmarke nicht; der einzige große Hebel ist die Platzierung (Geräteexperten, +17–24 %), kein Kernel. Der Geräte-Kaltprefill (−22 % bei 65K, −34 % bei 200K) ist als nächster Kandidat benannt, aber ohne isolierte Ursache und ohne Paarbeleg nicht umgesetzt. Nsight-Kerndaten bleiben auf diesem WDDM-Host nicht verfügbar.

Das Originalrepo misst Qwen4 auf einer RTX 5090 mit residenten NVFP4-Experten, FP8-KV, deaktivierter Vision und einem anderen Artefakt. Schon dort unterscheiden sich C++-Copy-Edit und strukturiertes JSON deutlich in der Draft-Akzeptanz. Für SM89 übernehmen wir diese Trennung der Lasten. Ein synthetischer JSON-Test dient zur Diagnose, ein Coding-Replay entscheidet über den Standard. [Originalmessung am untersuchten Stand](https://github.com/Neroued/ninfer/blob/22fefbb3784a7416c15b3995a0c1365311b95777/docs/performance/qwen4-35b-a3b.md)

| Befund im IQ4_XS-Replay | Nächster gezielter Versuch |
|---|---|
| Lange TTFT bei wiederholten Tool-Turns, viele erneut verarbeitete Prompttokens | Cache-Treffer, Restore-Zeit und tatsächlich wiederverwendete Tokens prüfen. Reclaim und Wiederherstellung am langen Folgeturn profilieren. Der Fork enthält bereits die Heap-basierte Opferauswahl. Nur bei verbleibender CPU-Wartezeit den neueren Scheduling-Ansatz untersuchen. [Lokaler Backport-Stand](docs/neroued-sm89-roadmap.md) · [Upstream-Reclaim und Scheduling](https://github.com/Neroued/ninfer/commit/2e8058461) |
| Verify dominiert auch bei warmem Expertencache | Mit Nsight Systems Transferlücken von GPU-Zeit unterscheiden. Bei einem dominanten IQ-Expertenkernel dessen reale Blockformate, geroutete Zeilen und Verify-Breiten auf SM89 messen. Eine geänderte CPU/GPU-Arbeitsteilung muss bitgleiche Expertenprodukte erhalten. |
| Proposal dominiert bei hoher Trefferquote | Bereits gruppierte QKV-/Kontextprojektionen als Baseline verwenden. Im [lokalen Drafter](src/models/qwen4_exp/dflash2.cpp) die teuerste verbleibende Stufe isolieren. Nur für diese Stufe eine Ada-Variante des [Upstream-Operatorpfads](https://github.com/Neroued/ninfer/commit/cb6b94f05) gegen den bestehenden Q8_0-Pfad testen. |
| Kalter langer Prompt dominiert, Folgeturns sind schnell | Prefill-Chunkgröße um den vorhandenen Wert 1.024 bei gleichem Prompt variieren. Erst bei identifiziertem GPU-Engpass den dominanten GDN-, Sparse-Attention- oder Expertenkernel untersuchen. Prefillgewinn gegen Workspace, TTFT und nachfolgenden Decode abwägen. |

Für jede Kerneländerung gespeicherte Blöcke mit ihren Skalen unabhängig dekodieren, reale Modellformen und Routengrenzen gegen den [numerischen Op-Vertrag](docs/maintainer/op-development.md) prüfen und anschließend P0 wiederholen. SM89-Routen über das bestehende Geräteprofil auswählen. Architekturübergreifend geteilte Änderungen benötigen die betroffenen Familien- und Plattformprüfungen. Neuquantisierung, weniger Reasoning-Tokens und verkürzter Kontext würden die Vergleichsgrundlage verändern.

Der frühere WDDM-Nsight-Systems-Trace lieferte auf diesem Host weder verwertbare CUDA-Kerneldaten noch die erwarteten NVTX-Ranges. Vor einer längeren Aufnahme einen einzelnen kurzen Call auf sichtbare CUDA-Ereignisse prüfen. Bei gleicher Einschränkung Proposal-/Verify-Events und die vorhandene eager Stage-Messung für die Attribution verwenden. Den gepaarten Durchsatz anschließend ohne diese Diagnoseoptionen messen. [Profilinggrenzen §5](docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md)

### Wann sich Entwicklungsarbeit am Hybridpfad lohnt

1. **CPU und GPU überlappen bereits Arbeit.** Für eine langsame Verify-Runde die Zeit bis zur letzten benötigten CPU-Teilantwort neben die letzte GPU-Kopie und den Abschluss des GPU-Kernels legen. Endet die CPU zuerst, bringt ein schnelleres CPU-Skalarprodukt für diese Runde allenfalls indirekt etwas. Endet sie wiederholt zuletzt, die tatsächlich verwendete SIMD-Route und die Verteilung der Arbeit auf die Threads untersuchen. Ausgangspunkte sind die [GGUF-CPU-Produkte](src/ops/moe_experts/gguf_expert_cpu.cpp) und der [GGUF-GPU-Pfad](src/ops/moe_experts/moe_experts_gguf.cu).
2. **Kosten je Miss messen.** Zwei Schichten mit ähnlicher Misszahl können unterschiedlich viele Bytes kopieren. Für die auffälligen Schichten Zahl und Typ der betroffenen Gewichtsblöcke, Kopiergröße und nicht überdeckte Wartezeit erfassen. Nur wenn kleine Kopien den kritischen Pfad dominieren, die Zusammenfassung benachbarter Transfers in den bestehenden begrenzten Puffern untersuchen. Der Vergleich umfasst auch zusätzliche Hostkopien und belegten Speicher.
3. **Den maximal möglichen Gewinn abschätzen.** Beansprucht eine Stufe beispielsweise 20 % der nicht überlappten Rundenzeit, verkürzt ihre Halbierung die Runde rechnerisch um höchstens 10 % bei gleicher Tokenzahl. Das ist eine Auswahlhilfe für Kandidaten. Der Nachweis erfolgt mit bestätigten Tokens pro Sekunde und Zeit bis zum bestandenen Patch.
4. **Beim Qwen4-Artefakt nachweisen.** Änderungen an CPU-Produkten zuerst gegen die unabhängig dekodierten GGUF-Blöcke und auf bitgleiche Ergebnisse der verfügbaren SIMD-Backends prüfen. Dann CPU- und GPU-Ergebnisse am betroffenen Format und an der Geometrie 2.048 × 512 vergleichen, einschließlich gemischter Treffer und Misses einer Verify-Runde. Erst danach die Route im vollständigen Hybridserver messen. [GGUF-Expertentest und seine Orakel](tests/ops/test_gguf_expert_cpu.cpp)

## Messwerte aus den vorhandenen Serverlogs gewinnen

Der Launcher legt pro Sitzung `launch.json`, `console.log` und `requests.jsonl` unter `logs/qwen4-iq4xs/` ab. Beim isolierten Start oben stehen die tatsächlich wirksamen Argumente im Ereignis `server_start`. Für jedes Paar die Startversion und effektive Cachegröße festhalten. Zusammengehörige Logzeilen über `server_instance_id` und für einzelne Requests zusätzlich über `request.request_id` zuordnen. [Implementierung der JSONL-Ereignisse](src/serve/request_log.cpp)

| Frage | Quelle und Berechnung | Grenze der Aussage |
|---|---|---|
| Wie viel Expertentransfer fällt je Token an? | Über dasselbe Messfenster die `throughput`-Intervalle summieren: Σ `experts.transferred_bytes` / (2²⁰ × Σ `tokens.committed_decode`). Cachetreffer als Σ `experts.hits` / Σ `experts.routes`. | Die Expertenfelder sind bereits Intervalldifferenzen. Prefill-Verkehr ist enthalten. Ein Intervall über mehrere Turns kann keinem einzelnen Request exakt zugeschrieben werden. Bei null Decode-Tokens nur Bytes ausweisen. |
| Warum ändert sich die TTFT? | In `request_done` die Felder `timings_seconds.ttft`, `prefill` und `vision` mit `result.computed_prefill_tokens` und `result.prefix_cache_hit_tokens` auswerten. Mediane für Erstturn, Folgeturn und Bildturn getrennt bilden. | Bildverarbeitung, Wiederherstellung und neue Prompttokens kosten unterschiedliche Zeit. Bei gleichem Promptumfang kann der tatsächlich berechnete Anteil stark variieren. |
| Ist der Drafter schneller oder trifft er häufiger? | In `request_done.speculative` die Summen von `accepted_tokens`, `drafted_tokens`, `draft_seconds` und `rounds` bilden. Akzeptanz als Quotient der Tokensummen und Draftzeit als Sekunden je Runde angeben. `accepted_per_position` zeigt, wie häufig die hinteren Draftpositionen beitragen. | Für belastbare Verify-Zeit die Rundenmessung verwenden. Die gesamte Requestdauer umfasst auch Frontend, Prefill und Ausgabe. |
| Wann profitiert der Entwickler? | Beim Client Zeit vom Absenden bis zum ersten sichtbaren Inhalt, vollständigen Tool-Aufruf und bestandenen Test protokollieren. Tool-Laufzeit und Anzahl der nötigen Korrekturturns danebenstellen. | Der erste Stream-Chunk kann Reasoning enthalten. Ein schnellerer Textstrom hilft wenig, wenn der Agent einen weiteren Edit-und-Test-Zyklus braucht. |

Bei Sitzungssummen Durchsatz als gesamten Tokenzähler geteilt durch die dazugehörige Gesamtzeit ausweisen und den Nenner nennen (Decode-Zeit oder Wandzeit). Zusätzlich die paarweisen Ergebnisse je Aufgabe zeigen. Vorhandene Sessionmittel bleiben mit ihrer ursprünglichen Bezeichnung erhalten. Perzentile nur zusammen mit der Zahl der Requests angeben.

## Coding-Qualität und numerische Verträge

| Risiko | Prüfung | Kriterium |
|---|---|---|
| Ein schneller Kandidat überspringt notwendige Änderungen | Kleine Python-Aufgabe mit Randfällen, C++-Änderung mit zweitem Aufrufer und Refactor mit externen Verhaltenstests ausführen. Tests vor dem Lauf festlegen und nach dem Patch unverändert auswerten. | Für jedes Aufgaben-/Seed-Paar die Übergänge bestanden → fehlgeschlagen und fehlgeschlagen → bestanden getrennt berichten. Ein Verlust bei einer zuvor gelösten Aufgabe muss vor der Freigabe erklärt und behoben sein. |
| Tool- oder Streamingverhalten ändert sich | Stream bis zum terminalen Ereignis lesen. Funktionsnamen, vollständige JSON-Argumente, ID-Zuordnung und die folgende Tool-Antwort validieren. Fehlerpfad mit einem fehlschlagenden Test und anschließendem Korrekturturn einschließen. | Der Agent führt das beabsichtigte Tool aus und kann mit dessen Ergebnis den Auftrag abschließen. Transportfehler, Parserfehler und Tokenlimit einzeln zählen. |
| Wiederverwendung liefert veralteten Kontext | Einen Fehlerhinweis im letzten Tool-Ergebnis ändern, ersten Turn unverändert lassen. Kandidat mit frischer Ausführung desselben aktualisierten Verlaufs vergleichen. Einen Fall über die 2.048-Token-Fenstergrenze des Drafters führen. | Die Antwort berücksichtigt den neuen Fehler und entspricht im deterministischen Vergleich dem frischen Verlauf. Gelesene Cachetokens und berechnete Tokens erklären die Latenz. |
| Vision funktioniert beim Start, aber der Agent verliert Bildinformationen | Ein festes UI-Bild mit eindeutigem Defekt und einem zweiten, gezielt veränderten Zustand verwenden. Dem Modell jeweils denselben Auftrag mit dem passenden Bild geben. | Der Patch behebt den jeweils sichtbaren Fehler und besteht den dazugehörigen Verhaltenstest. Anschließend funktioniert ein Text-Folgeturn in derselben Sitzung. |

Für Änderungen am Drafter liefert der vorhandene Realmodelltest unter anderem Evidenz zu Ausgabelimits, Checkpoint-Fortsetzung und fester/adaptiver Breite. Er setzt seinen eigenen 4.096er-Kontext und prüft einen anderen Speicherplan als der Produktionslauncher. Die Bild-, Langkontext- und normalen Samplingfälle oben bleiben eigenständige Prüfungen. Die folgenden Befehle wählen auf der **freien** GPU explizit IQ4_XS, Host-Experten und K6. Die Engram-Datei muss derjenigen aus dem getesteten Hybridstart entsprechen.

```powershell
$env:NINFER_QWEN4_EXP_ARTIFACT = (Resolve-Path 'models/Qwen4-Heretic-UD-IQ4_XS-v2-denseonly-Vision-MTP-DFlash2-Q8_0.ninfer').Path
$env:NINFER_QWEN4_EXP_NGRAM_TABLE = (Resolve-Path 'models/Qwen4-Engram-IQ4_NL.ninfer').Path
$env:NINFER_QWEN4_EXP_EXPERTS = 'host'
$env:NINFER_QWEN4_EXP_EXPERT_CACHE_MIB = '12000'
$env:NINFER_QWEN4_DFLASH2_TEST_K = '6'
ctest --test-dir build-rtx4090 -R '^ninfer_qwen4_exp_dflash2_contracts_real$' --output-on-failure
```

## P6 · Qualifikation des Finalisten am öffentlichen Serverinterface — [x] bestanden (05.12.2026)

**Ergebnis (siehe [Messkampagne P6](#p6--qualifikation-des-finalisten--bestanden)):** Default-Profil 288,8 gewichtete tok/s über acht Fälle, Geräteprofil 339,1; 130K- und 200K-Retrieval, Bild, Tool-Replay 2/2, Prefix-Cache 99,9 %, keine Recovery; Antwort-Hashes und Perplexity zwischen beiden Platzierungen identisch. Der TaskQ-Agentenlauf bestand einmal 12/12 (80/80) und ist als Qualitätspaar wegen Clientvarianz nicht belastbar.

**Kurzer Funktionstest vor langen Läufen.** In einer zweiten Konsole gegen den Benchmark-Port senden. Dieselben aufgelösten Messages in beiden Armen verwenden. Die Beispiele enthalten echte Medien sowie überprüfbare Fakten. Das folgende Hilfsstück wandelt lokale Bild-/Videodateien für den OpenAI-Endpunkt in Data-URLs um. Für Zahlen zur Streaming-Latenz zusätzlich den Streamingclient einsetzen; dieser kurze Aufruf gibt die tatsächliche Usage und die Antwort zur Prüfung zurück. [Medien und Orakel](examples/cli/manifest.json)

```powershell
function Invoke-QwenFixture([string]$Path, [int]$Limit = 256) {
    $messages = @(Get-Content $Path -Raw -Encoding utf8 | ConvertFrom-Json)
    foreach ($message in $messages) {
        if ($message.content -is [string]) { continue }
        $parts = foreach ($part in $message.content) {
            if ($part.type -in 'image','video') {
                $kind = $part.type
                $mime = if ($kind -eq 'video') { 'video/mp4' } else { 'image/png' }
                $data = [Convert]::ToBase64String([IO.File]::ReadAllBytes((Resolve-Path $part.$kind).Path))
                $field = $kind + '_url'
                @{ type=$field; $field=@{url="data:$mime;base64,$data"} }
            } else { $part }
        }
        $message.content = @($parts)
    }
    $body = @{model='qwen4-35b-a3b'; messages=$messages; temperature=0; seed=42
              max_tokens=$Limit; chat_template_kwargs=@{enable_thinking=$false}}
    $json = $body | ConvertTo-Json -Compress -Depth 20
    Invoke-RestMethod 'http://127.0.0.1:8081/v1/chat/completions' -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($json))
}
Invoke-QwenFixture 'examples/cli/messages/scenario_code_python.json'
Invoke-QwenFixture 'examples/cli/messages/scenario_structured_jsonl.json'
Invoke-QwenFixture 'examples/cli/messages/multi_image_compare.json' 96
Invoke-QwenFixture 'examples/cli/messages/video_temporal.json' 128
Invoke-QwenFixture 'bench-results/heretic-ud-iq3s-mtp-dflash2-200k-20261205/prompt-200000.json' 256
```

Beim Bildvergleich müssen links zwei und rechts drei rote Kreise sowie der neue gelbe Stern erkannt werden. Das Video muss die zeitliche Reihenfolge und den Endmarker korrekt wiedergeben. Danach einen Bild-Tool-Text-Folgeturn und einen Prompt mit langem Text **und** Bild prüfen. Für Langkontext zählt die gemeldete `usage.prompt_tokens` einschließlich Template und Medienexpansion. Verifizieren: mindestens ein vollständiger Request mit ≥200.000 echten Eingabetokens und natürlicher bzw. budgetgemäßer Ausgabe innerhalb 204.800; zusätzlich ein Grenzpaar mit exakt passendem Gesamtbudget und Überschreitung um ein Token mit dokumentiertem API-Verhalten. Am Testprompt eine beantwortbare inhaltliche Referenz nahe Anfang, Mitte und Ende platzieren. Die ältere 200K-Datei ist ein lokaler vorbereiteter Eingang; bei abweichender Tokenisierung die Füllung anhand der tatsächlichen Engine-Zählung anpassen. Clientkappung (Produktionskommentar 196.608) und Servergrenze getrennt ausweisen. Realer Qwen-Code-Client und direkter API-Grenztest ergänzen einander.

**Realer Agentenauftrag.** In einem neuen leeren Projekt aus der lokalen TaskQ-Spezifikation starten. Nur die Aufgabenstellung kopieren. Der unabhängige Prüfer liegt außerhalb des Agentenprojekts. Für A und B frische Verzeichnisse, identischen Qwen-Code-Client, gleiches Reasoning-/Zeitbudget und denselben funktionalen Prüfer verwenden. Im Stream die tatsächlich aufgerufenen Tools prüfen. Bei einem früheren Lauf wurden trotz gewünschter Toolliste keine Shell-Aufrufe beobachtet. Ein lokaler früherer TaskQ-Versuch endete nach 301 s mit Agentencode 55 und fehlgeschlagenen Eigen- und Abnahmetests; der qualifizierte frühere Einzelarm mit 12/12 ist ebenfalls kein gepaarter Qualitätsvergleich.

```powershell
$task = (Resolve-Path 'coding-benchmarks/taskq-qwen4-20261205-002727').Path
$project = New-Item -ItemType Directory -Path ("profiles/bench/taskq-" + [guid]::NewGuid())
Copy-Item (Join-Path $task 'project/SPEC.md') $project.FullName
Push-Location $project.FullName
try {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    qwen.cmd --auth-type openai --openai-base-url http://127.0.0.1:8081/v1 --openai-api-key local-benchmark --model qwen4-35b-a3b --approval-mode auto-edit --output-format stream-json --max-session-turns 100 'Read SPEC.md and implement TaskQ in this workspace.' > agent.jsonl
    $agentExit = $LASTEXITCODE
    py -3.11 -m unittest discover -s tests -v
    $ownExit = $LASTEXITCODE
    py -3.11 (Join-Path $task 'acceptance.py') $project.FullName
    [pscustomobject]@{Agent=$agentExit; OwnTests=$ownExit; Acceptance=$LASTEXITCODE; Seconds=$timer.Elapsed.TotalSeconds}
} finally { Pop-Location }
```

**Gezielte Stabilitätsprüfung:** Die bereits vorgesehenen funktionalen Coding-, Tool-, Vision- und Langkontexttests am Finalprofil durchführen. Dabei OOMs, Engine-Recoveries, Hänger, defekte Streams und auffälligen Speicheranstieg erfassen. Kein zeitbasierter Dauertest und kein zusätzlicher Dauertest-Supervisor erforderlich (Betreiberentscheidung).

### Rückkehr zur dokumentierten Hybrid-Baseline

Vor dem ersten neuen Build den laufbaren Buildordner bzw. das zusammengehörige App-/DLL-Paket außerhalb des Buildbaums sichern. Der gegenwärtig geprüfte lokale Server hat SHA-256 `7e51298b2e4ea8d879e96afc5647bfeda60d97a01922753357047290e46598c4` und meldet `9c6ea5565`. Der Hash identifiziert die heute vorliegende EXE; das historische Log enthält eine Buildkennung, keinen EXE-Hash. Modell, Engram, Launch-JSON und optional verwendete Profil-/Umgebungsdateien eindeutig zuordnen. Das lokale Modellmanifest nennt SHA-256 `896fb33b36e645077daec42be27298d85b2c604d759a4e0b87f974a31e2d6ac8`. `auto` muss beim Restore im Startlog wieder das **eingebaute** 168-Schlüssel-Profil melden.

Den Benchmarkserver geordnet stoppen. Ohne Produktivänderungen genügt anschließend `qwen4.bat vision hybrid --check` und `qwen4.bat vision hybrid` aus dem Repo-Stamm. Nach einem späteren Rebuild das gesicherte Paket mit den Argumenten aus `launch.json` und einem **neuen** Logziel starten. Selektive Bench-Umgebungsvariablen vorher aus der Shell entfernen. Nachweis der Rückkehr: Buildkennung und DLL-Paket, Artefakt, K6/0,6, 12.000 MiB angefordert, INT8/32.768, 204.800 Kontext, residente Vision und `auto`-DMA prüfen. Einen festen Toolfall erfolgreich abschließen und den Durchsatz gegen den gemessenen A/A-Bereich prüfen. Eine erneute GPU-only-Kampagne ist dafür entbehrlich.

Beispiel für die lokale Sicherung vor dem nächsten Build. Ggf. außerhalb von `apps` aufgelöste Laufzeitbibliotheken und deren Suchpfade ebenfalls sichern. Mit einem Restore-Probestart am isolierten Port prüfen, ob das Paket eigenständig lädt.

```powershell
$baselineDir = Join-Path (Get-Location) ("profiles/bench/baseline-9c6ea5565-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $baselineDir | Out-Null
Copy-Item -Recurse -LiteralPath 'build-rtx4090/apps' -Destination (Join-Path $baselineDir 'apps')
Copy-Item -LiteralPath 'logs/qwen4-iq4xs/20261205-143733-438/launch.json' -Destination $baselineDir
Get-FileHash (Join-Path $baselineDir 'apps/ninfer-serve.exe')
& (Join-Path $baselineDir 'apps/ninfer-serve.exe') --version
```

## Freigabe

Eine Launcher- oder Kerneländerung wird Standard, wenn die gepaarten Coding-Läufe bei gleicher Qualität einen wiederholbaren Zeitgewinn zeigen und keine reproduzierbare Regression einer zugesagten Lastklasse offenbleibt. Im Ergebnisbericht pro Profil bestandene Aufgaben, langsamste Zelle, Streuung, Speicherbedarf und geprüfte Kontextlänge veröffentlichen. Bei einem klar begrenzten Vorteil die genauen Einsatzbedingungen dokumentieren. Weitere Gewinne über die gemessene Hybrid-Referenz hinaus sind offen.

**Freigabestand 05.12.2026.** Übernommen ist genau eine Änderung: `qwen4.bat` fordert `--expert-cache-mib 13000` statt 12.000 an (12.762 MiB effektiv, +4,17 % gewichtet, 21 % weniger Transfer, alle Greedy-Antworten unverändert, Reserve 0,99 GiB). Neu ist außerdem die Auswahl `device` im Launcher (`qwen4.bat vision device`), die alle gerouteten Experten auf die GPU legt: +17–24 % Decode, 22–34 % langsamerer Kaltprefill, 0,23 GiB Reserve, residente Vision und 204.800 Kontext geprüft. Dieses Profil bleibt ausdrücklich **opt-in**, weil der Gewinn mit dünner Speicherreserve und langsamerem Kaltprefill bezahlt wird. Kein neues Stable-Release; die Veröffentlichung entscheidet der Betreiber.

**Generisch gegenüber PC-spezifisch.** Generisch und damit auf andere 24-GiB-Karten übertragbar sind: die Anforderung `--expert-cache-mib 13000` (der Speicherplan deckelt selbst, eine kleinere Karte bekommt automatisch weniger), K6 mit `draft-min-p 0.6`, KV `int8` mit 32.768 residenten Tokens, Prefill-Chunk 1.024, eingeschaltete CUDA-Graphen, der Verzicht auf adaptive Breite und die Auswahl `device` als bewusst zu treffende Abwägung. PC-spezifisch bleiben: die **effektiven** 12.762 MiB unter diesem WDDM-Budget, die 1.015 MiB Reserve, der Afterburner-Zustand, CCD-Zuordnung, Pfade zu Modell, Engram, Launcher und Logwurzel sowie der Gerätepfad mit seinen 0,23 GiB Reserve. Die Kalibrierungsdatei aus P3 wird nicht übernommen.

| Meilenstein | Ergebnis, mit dem die nächste Entscheidung möglich ist |
|---|---|
| Hybrid als Referenz festgelegt | Abgeschlossen. Die Sessionwerte oben bleiben der Ausgangspunkt für reale Nutzung. |
| Individuelle Gerätekalibrierung | Abgeschlossen: A–B–B–A ergab −4,37 % feste Prompts und −5,16 % Tool-Replay; eingebautes Profil bleibt Standard. Keine erneute Kalibrierung in dieser Runde. |
| Expertencache gewählt | **Abgeschlossen (05.12.2026): 13.000 MiB angefordert, 12.762 MiB effektiv, +4,17 % bei 11,88 statt 15,09 GiB Transfer; 14.000/16.000 gewähren denselben Cache. Übernommen.** |
| Speicherprofil und Draftbreite gewählt | **Abgeschlossen (05.12.2026): KV-Residenz bleibt 32.768 (`all` kostet 2,2 %), Draftbreite bleibt K6/0,6 (K5 −1,4 %, K7 ±0, adaptive Breite −10,3 %). Geprüft mit Bild und 200.000 Prompttokens in einer Sitzung.** |
| Änderung am Runtime-Code entschieden | **Abgeschlossen (05.12.2026): keine Codeänderung übernommen. Die Proposal-Kette ist mit 1,25–1,35 ms je Runde nicht der Engpass; der einzige große Hebel (Geräteexperten) ist eine Konfiguration und als Profil dokumentiert. Der Geräte-Kaltprefill bleibt als benannter nächster Kernel-Kandidat offen.** |
| Standardprofil freigegeben | **Abgeschlossen (05.12.2026): Launcher mit Cache 13.000, K6/0,6, INT8-KV/32.768, Chunk 1.024, Graphen an, residenter Vision, 204.800 Kontext. Qualifikation in P6: acht Funktionstests, 130K- und 200K-Retrieval korrekt, Bild korrekt, Tool-Replay 2/2, Perplexity und Greedy-Tokens identisch, keine Recovery. Schnellste Lastklasse JSON (384 tok/s), langsamste Zusammenfassung 65K (214 tok/s). Rückkehrpunkt: `profiles/bench/baseline-9c6ea5565-20261205/` mit EXE-Hash `7e5129…98c4`, `launch.json` und unverändertem Launcher-Abbild.** |

## v0.1.15: WaveCut 009f86c48 — Vision overlay und Media-Runden

18 Upstream-Commits (#643–645, einschließlich #642) integrieren. Konflikte in
Executor und Engine: Vision-Plan vor Rank-Allokation; vorhandene Shared-Span-Aliase
beibehalten, den experimentellen Shared-Span nur bei residenter Vision aktivieren.
Overlay besitzt einen eigenen Startup-Workspace und Stream-/Cache-Loan-Vertrag.
Keine Änderung am residenten Hybrid-Standard (13.000 MiB), keine Reserveabsenkung.

Neue Vergleichsprofile: configs/rtx4090-qwen4-iq4xs-hybrid-overlay.ini und
configs/rtx4090-qwen4-iq4xs-device-overlay.ini. Die historischen v0.1.14-Befunde
zur abgelehnten Overlay-Option gelten nur für den damaligen Stand. Neue Messwerte
nicht aus upstream 3090-Daten ableiten. A/B-Plan, DFlash2-Vision-Test und
Freigabebedingungen: [v0.1.15 Candidate](docs/releases/rtx4090-v0.1.15.md).
Gezielte Funktions- und Regressionstests statt zeitbasiertem Dauertest.

### Initiale v0.1.15-Messungen (05.12.2026)

Merge und Windows-SM89-Source-Build erfolgreich, fünf CPU-Tests bestanden.
Device-Vision-DFlash2-Parität inkl. drei Bildern und gleichzeitiger Textanfrage
bestanden; residenter Shared-Span-Orakeltest weiterhin bit-identisch.
Device 200K kalt: TTFT 32,5986 → 26,9932 s (-17,20 %), freier VRAM
305,9 → 828,0 MiB, regulärer 2K-Span ohne experimentellen Schalter.
Decode bei 200K 276,524 → 275,796 tok/s; gemischt 362,991 → 364,059 tok/s.
Hybrid 65K: resident 13000 / effektiv 12762 MiB 287,632 tok/s;
overlay 13000 / 12872 MiB 296,431; overlay 14000 / 13666 MiB 301,591;
overlay 16000 / 13666 MiB 299,208. 14K ist der Kandidat; 16K gewährt
keinen zusätzlichen Cache. Feste Antworten identisch, 12/12 Tool-Aufgaben,
keine Recoveries. Einzelmessungen, noch keine Übernahme als Standard.
Vollständige Daten und offene Abnahme: docs/releases/rtx4090-v0.1.15.md.
