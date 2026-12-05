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
| qwen4.bat (lokaler Launcher) verwendet Host-Experten, 12.000 MiB angeforderten Expertencache, DMA-Anteil `auto`, INT8-KV mit 32.768 residenten Tokens, RAM-Engram, Prefill-Chunks von 1.024 und DFlash2 K6 mit `draft-min-p 0.6`. Vision ist standardmäßig resident, die Nebenläufigkeit ist 1. | qwen4-gpu-only.bat (lokaler Launcher) setzt den DMA-Anteil auf 1. Beide Starts behalten die Experten im Host-RAM. Vollständige GPU-Residenz ist ein eigener Versuch mit `--expert-residency device`. |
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
| 3 | Prefill-Chunks, Graphen und lokales Profil beim besten K | Vor allem kalte TTFT und Verify-Kosten; historische IQ3_S-Chunkgewinne kosteten Decode-Leistung | Klein bis mittel / weniger Reserve, thermischer Drift |
| 4 | IQ3_S-V2-Geräteexperten und Original-Qwen4 gegen qualifiziertes IQ4_XS | GPU-Residenz kann Transferwartezeit vermeiden. IQ3_S bleibt ein Modellwechsel mit eigener Qualitätsprüfung | Mittel / Kapazität, Coding-Qualität |
| 5 | Nur belegten Engpass entwickeln, danach Finalist mit Bild/200K/8 h | Größere Eingriffe erst bei End-to-End-Zeitanteil, der die Entscheidung ändern kann | Mittel bis hoch / Numerik, Ressourcen, Stabilität |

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

## P0 · Vergleich und Qualitätsabnahme festlegen

1. **Eine wiederholbare Coding-Sitzung einfrieren.** Mindestens einen Python-Bugfix, einen C++-Patch über mehrere Dateien, einen Refactor mit unveränderten Tests und einen bildgestützten UI-Fix aufnehmen. Für jeden Fall Startrevision, Prompt, erlaubte Tools, Bild, Zeit- und Tokenbudget sowie unabhängige Abnahmetests festlegen. Jede Wiederholung mit frischer Arbeitskopie starten. Einen langen Folgeturn mit Tool-Ergebnissen und wiederverwendbarem Präfix einschließen. Der vorhandene [Agentic-A/B-Replay](bench/agentic_ab/README.md) liefert vergleichbare Servermetriken für identische Turns. Ein separater, geschlossener Agentenlauf liefert den Patch und sein Testergebnis.
2. **Gleiches Arbeitsvolumen herstellen.** Für den schnellen Screen kurze Turns und 8K Eingabetokens verwenden. Finalisten zusätzlich bei 32K, 128K und bis zu 200K prüfen, jeweils mit Platz für die geplante Ausgabe. Für die reine Decode-Messung dieselbe Zahl tatsächlich erzeugter Tokens verwenden. Für die Coding-Aufgabe natürliche Stopps und das reguläre Ausgabelimit beibehalten. Kalten Erstprompt und warmen Folgeturn getrennt ausweisen.
3. **Zwei Qualitätsprüfungen durchführen.** Bei Greedy-Decoding Token-IDs für Text, Tool-Argumente und einen Bildprompt vergleichen, einschließlich erster Ausgabe nach Prefill und Fortsetzung nach verworfenem Draft. Dafür den [DFlash2-Realmodelltest](tests/models/qwen4_exp/test_dflash2_contracts_real.cpp) mit explizitem Artefakt und Engram ausführen und einen Skip als offen werten. Im normalen Sampling beide Arme mit identischen Seeds, Template, Reasoning-Effort und Budgets prüfen. Pro Aufgabe pass@1, Build, Tests, Tool-Schema, Abbrüche und `finish_reason` erfassen. Bei einer neu fehlgeschlagenen Aufgabe oder ungeklärter Greedy-Abweichung die Freigabe stoppen.
4. **Geschwindigkeit paarweise bewerten.** Auf derselben freien GPU Warm-up verwerfen und die Reihenfolge A/B, B/A wechseln. Treiber, Build, VRAM-Budget, Takt, Sampling und Cache-Zustand protokollieren. Primär die Wandzeit bis zum bestandenen Patch messen. Ergänzend TTFT, Prefill-tok/s, bestätigte Decode-tok/s und Zeit zwischen Stream-Ausgaben ausweisen. Fehlversuche und Timeouts mit ihrem Budget mitzählen. Für Finalisten mehrere unabhängige Paare je Lastklasse messen und Median, Streuung sowie schlechtesten Fall berichten. Bei unklarer Richtung bleibt der aktuelle Launcher Referenz.

## P1 · GPU-Speicher zwischen Experten und Kontext aufteilen

**Nächster Versuch:** Auf dem Hybridprofil die angeforderten 12.000 MiB Expertencache mit einer größeren, laut Speicherplan tragfähigen Einstellung vergleichen. DFlash2 K6, Vision, KV-Residenz und DMA-Anteil bleiben für dieses Paar fest. Zuerst dieselben Coding-Turns bei 64–96K und 96–128K wiedergeben: Dort lagen der größte und der kleinste beobachtete Hybridvorsprung. Entscheidend ist, ob der zusätzliche VRAM bei bereits 95,16 % Cache-Treffern die Transfermenge und die Zeit bis zum bestandenen Patch weiter senkt. Median-TTFT und VRAM-Reserve mit ausweisen.

| Reihenfolge | Jeweils eine Änderung | Entscheidung |
|---|---|---|
| 1 | Den größeren Cache gegen den Hybrid-Ausgangswert messen. Effektiv gewährten Cache aus dem Startlog ablesen. | Nur weiter erhöhen, solange weniger Transfers die Aufgabenzeit verkürzen und unter WDDM Reserve bleibt. Bei Paging, Startfehler oder Stillstand den letzten tragfähigen Punkt dokumentieren. |
| 2 | Bei Langkontext denselben Expertencache halten und `--kv-resident 32768` gegen eine größere tragfähige Grenze bzw. `all` vergleichen. | Zeit für KV-Transfers, TTFT und Decode jenseits der Residenzgrenze prüfen. Falls der Runtime-Plan dafür Expertencache abzieht, den tatsächlichen Tausch in MiB mitberichten. |
| 3 | Vollständige Geräteexperten nur bei passendem Speicherplan mit identischem KV, Kontextlimit und Vision versuchen. Textbetrieb separat als Diagnose messen. | Nur ein bei 200K und mit Bild erfolgreich ausgeführter Kandidat kann das volle Launcherprofil ersetzen. Ein Gewinn bei kleinerem Kontext kann ein entsprechend begrenztes Profil begründen. |

### Erster ausführbarer Vergleich

Arm A fordert 12.000 MiB an. **13.000 MiB sind der vorgeschlagene erste Kandidat** für B, sofern der Speicherplan Reserve lässt. Bei identischer effektiver Zuteilung endet der Größenvergleich an dieser Stelle. Falls B bei der vorgesehenen Bild- oder Kontextlast ins Paging gerät, A als Referenz behalten und den Versuch mit größerem residentem KV separat bewerten.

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

## P2 · DFlash2 nach Zeit pro bestätigtem Token einstellen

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

## P3 · Arbeitsplatzprofil unter Windows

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

### Kalibrierung bei aktivem Afterburner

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

## P4 · IQ3_S V2 und Original-Qwen4 gegen IQ4_XS V2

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

## P5 · Den gemessenen Engpass im Fork bearbeiten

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

## P6 · Qualifikation des Finalisten am öffentlichen Serverinterface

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

**Acht Stunden Stabilität – erst nach Qualitätsabnahme.** Einen einzigen Benchmarkserver im vollständigen Finalprofil acht Stunden ohne Neustart betreiben. Ein Supervisor muss die Frist pro Auftrag durchsetzen, Ausfälle und Timeouts zählen und die externen Prüfer ausführen. Der kurze `scored_replay.py` begrenzt sein eigenes Aufnahmefenster auf 900 s und bildet allein keinen Achtstundentest. Ein portabler Treiber für diesen gemischten Dauertest bleibt ein Entwicklungsarbeitspaket. Seine Bausteine und Abnahme sind festgelegt:

1. Nach separat protokolliertem Warm-up tatsächliche Agentenaufträge rotieren: Bugfix, Refactor, TaskQ mit Tests, Tool-Fehlerbehebung, Bildauftrag und lange Fortsetzung. Pro Stunde mindestens einen echten Bildturn und eine lange Sitzung einstreuen. Aufgabenvarianten und Seeds vor dem Lauf fixieren. Einen laufenden Auftrag an der 8-h-Grenze separat ausweisen. Bei einem früheren Ausfall endet der Lauf als fehlgeschlagen.
2. Durchgehend pro Request die Servermetriken und pro Aufgabe die Client-Wandzeit sichern. Logrotation berücksichtigen: die konfigurierten acht 64-MiB-Dateien reichen nur, wenn der frühe Teil noch verfügbar ist. Im Benchmarkarm Dateien vor Rotation archivieren oder die Aufbewahrung passend dimensionieren. Pro Viertelstunde Temperatur, Taktschwankungen, VRAM-Budget, Host-Commit, Pinned-/Cachebelegung soweit messbar, PCIe und Recovery-/Fehlerzähler auswerten. Ersten und letzten identischen Kontrollauftrag im warmen Zustand vergleichen.
3. Bestehen verlangt acht Stunden bediente Arbeit, keine ungeplanten Neustarts, Engine-Recoveries, OOMs, Hänger, defekten Tool-Streams oder unerklärten Qualitätsverluste. Gleiche Kontrollaufgaben dürfen nach dem Aufwärmen keinen fortlaufenden Speicheranstieg oder dauerhaften Latenzverlust zeigen. Ausfälle vollständig zählen. Gewichteten Decode über alle erfolgreichen Requests **zusammen mit** Erfolgsquote, Aufgaben pro Stunde, P50/P95 bis zum bestandenen Patch, längstem Stall, schlechtester Kontextklasse und Thermalverlauf berichten. Die 300-tok/s-Marke bleibt ein getrennt auszuweisendes Ziel.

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

| Meilenstein | Ergebnis, mit dem die nächste Entscheidung möglich ist |
|---|---|
| Hybrid als Referenz festgelegt | Abgeschlossen. Die Sessionwerte oben bleiben der Ausgangspunkt für reale Nutzung. |
| Expertencache gewählt | Gepaarte Ergebnisse für 12.000 MiB und den ersten tragfähigen Kandidaten, effektive MiB, Transfer je Token, TTFT und bestandene Patches. Bei gleichem effektivem Cache direkt zur KV-Frage übergehen. |
| Speicherprofil und Draftbreite gewählt | Das ausgewählte Paar aus Experten- und KV-Residenz ist bei langen Folgeturns und Vision tragfähig. Der K-Vergleich weist Zeit und bestätigte Tokens je Runde für Code und Tool-Aufrufe aus. |
| Änderung am Runtime-Code entschieden | Ein Profil erklärt einen ausreichend großen Anteil der Wartezeit. Für einen implementierten Kandidaten liegen Op-/Vertragstest und End-to-End-Vergleich vor. Bei fehlendem messbarem Gewinn wird der Kandidat verworfen. |
| Standardprofil freigegeben | Exakte Startparameter, getestete Hardware, schnellste und langsamste Lastklasse, Qualitätsergebnisse und Speicherreserve dokumentieren. Den bisherigen Hybridstart als reproduzierbaren Rückkehrpunkt festhalten. |
