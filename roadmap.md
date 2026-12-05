# Qwen4 auf der RTX 4090 schneller machen

**Ziel:** Die Zeit vom ersten Coding-Auftrag bis zum bestandenen Abnahmetest auf einer RTX 4090 mit 24 GiB senken. Referenz ist der lokale Server mit `Qwen4-Heretic-UD-IQ4_XS-v2-denseonly-Vision-MTP-DFlash2-Q8_0.ninfer`, einem aktiven Coding-Agenten und bis zu 204.800 Kontexttokens einschließlich Ausgabe. Eine Änderung am Standardprofil setzt voraus, dass zuvor gelöste Aufgaben weiterhin bestehen, Tool-Aufrufe funktionieren und Vision verfügbar bleibt.

## Geltungsbereich und Verlauf

Diese Roadmap dokumentiert die nächsten Optimierungsschritte für den lokalen RTX-4090-Coding-Server. Die Startdateien, Rohdaten und Konvertierungsarbeiten sind bewusst lokale Arbeitsartefakte; konkrete lokale Protokollpfade dienen der Reproduktion auf dem Messrechner. Öffentliche Startprofile, Modell-Downloads und technische Hinweise: [Qwen4-Anleitung](docs/qwen4-35b-a3b.md). Die vorherige Release-Roadmap bleibt vollständig in der [Git-Historie](https://github.com/spk-c/ninfer-all-rtx4090/blob/b4ca60429/roadmap.md) erhalten. Die unten aufgeführten Sitzungsergebnisse sind nicht als kontrollierte Paarmessung oder allgemeiner Qualitätsnachweis zu verstehen.

## Ausgangspunkt am 5. Dezember 2026

Der Konvertierungsbericht weist das Zielartefakt als `2531f8a97cf44f5eaa766ff8cf8ca07c` aus. Die 40 Textschichten arbeiten mit Hidden-Size 2.048. Pro MoE-Schicht werden acht von 256 Experten der Breite 512 gewählt. Der angehängte Q8_0-Drafter belegt 539.150.848 Byte und hat fünf Schichten mit einem Attention-Fenster von 2.048 Tokens. Diese Geometrie bestimmt die Expertentests, die sinnvollen Verify-Breiten und den Grenztest für die Fortsetzung einer Sitzung.

| Was vorliegt | Bedeutung für den ersten Versuch |
|---|---|
| Das lokale Artefakt ist 21.957.185.792 Byte groß. „denseonly“ bezeichnet die vom Heretic-Adapter geänderten Gewichte. Das Basismodell ist ein Qwen4-35B-A3B mit gerouteten Experten. Q8_0 bezeichnet hier den DFlash2-Drafter. | Das vorhandene Modell einschließlich Engram-Tabelle unverändert verwenden. Expertenplatzierung ist auch bei dieser Variante ein relevanter Hebel. |
| qwen4.bat (lokaler Launcher) verwendet Host-Experten, 12.000 MiB angeforderten Expertencache, DMA-Anteil `auto`, INT8-KV mit 32.768 residenten Tokens, RAM-Engram, Prefill-Chunks von 1.024 und DFlash2 K6 mit `draft-min-p 0.6`. Vision ist standardmäßig resident, die Nebenläufigkeit ist 1. | qwen4-gpu-only.bat (lokaler Launcher) setzt den DMA-Anteil auf 1. Beide Starts behalten die Experten im Host-RAM. Vollständige GPU-Residenz ist ein eigener Versuch mit `--expert-residency device`. |
| Beide lokalen Vision-Starts vom 5. Dezember meldeten 11.872 MiB tatsächlichen Expertencache, 4.350 MiB Workspace und 10.986 MiB Engram im RAM. Ihre Binärversion enthält `9c6ea5565`, der ausgecheckte Fork steht auf `b4ca60429`. | Vor dem Vergleich Binärversion und aufgelöste Argumente über `qwen4.bat vision hybrid --check` festhalten. Für Konfigurationstests in beiden Armen dieselbe Binärdatei verwenden. |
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

| Kontextgröße | Hybrid | GPU-only | Hybrid gegenüber GPU-only |
|---|---:|---:|---:|
| 64–96K | 264,5 tok/s | 211,0 tok/s | +25,4 % |
| 96–128K | 255,4 tok/s | 247,7 tok/s | +3,1 % |
| 128–160K | 258,4 tok/s | 245,3 tok/s | +5,3 % |

Hybrid generierte insgesamt **8,7 % schneller** und übertrug je Decode-Token rund **63 % weniger** Daten. Beim ersten Token lag Hybrid im Median 11 ms zurück. Die Sitzungen hatten unterschiedliche Requests, Ausgabelängen und Draft-Akzeptanz. Wie viel des Durchsatzgewinns allein auf die CPU entfällt und ob die Zeit bis zum bestandenen Patch ebenfalls sinkt, lässt sich daraus nicht bestimmen. Für die nächsten Änderungen dienen identische Coding-Turns und bestandene Abnahmetests als Vergleich.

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

Für beide Arme können die Argumente des dokumentierten Hybridstarts wiederverwendet werden. Das folgende PowerShell-Beispiel startet **einen** Arm aus dem Repo-Stamm auf Port 8081 und legt einen neuen Ergebnisordner an. Für B ausschließlich `$cacheMiB` ändern. Beide Server nacheinander auf der freien GPU ausführen. Die gespeicherten Argumente enthalten lokale Modellpfade und die Auswahl der zugehörigen Engram-Tabelle. Auf einem anderen Rechner die dort erzeugte Hybrid-`launch.json` verwenden.

```powershell
$cacheMiB = 12000
$launch = Get-Content 'logs/qwen4-iq4xs/20261205-143733-438/launch.json' -Raw | ConvertFrom-Json
$runDir = Join-Path (Get-Location) ("profiles/bench/qwen4-cache-{0}-{1}" -f $cacheMiB, [guid]::NewGuid())
New-Item -ItemType Directory -Path $runDir -Force | Out-Null
$serverArgs = [string[]]$launch.arguments
$overrides = @{
    '--expert-cache-mib' = "$cacheMiB"
    '--port' = '8081'
    '--request-log-jsonl' = (Join-Path $runDir 'requests.jsonl')
}
foreach ($key in $overrides.Keys) {
    $index = [Array]::IndexOf($serverArgs, $key)
    if ($index -lt 0) { throw "Argument fehlt im Startprotokoll: $key" }
    $serverArgs[$index + 1] = $overrides[$key]
}
& $launch.executable --version
& $launch.executable @serverArgs 2>&1 | Tee-Object -FilePath (Join-Path $runDir 'console.log')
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

Am gewählten Speicherprofil K4, K6 und K7 zunächst mit fester Schwelle 0,6 vergleichen. Erst danach die Schwelle für den besten Kandidaten variieren. MTP K2 und eine Generierung ohne Spekulation liefern Kontrollwerte für Kosten und Zielmodell-Ausgabe. DFlash2 und MTP sind alternative Startmodi desselben Artefakts. Jede Variante separat mit Kurzpatch, längerem Code-Edit und Tool-Folgeturn messen.

Pro Runde Vorschlagszeit, Verify-Zeit, akzeptierte Vorschläge, bestätigte Tokens und gesamte Rundenzeit erfassen. Maßgeblich ist die Summe der Rundenzeiten geteilt durch die Summe der bestätigten Tokens. Ein breiterer Draft lohnt sich, wenn seine zusätzlichen Treffer die Mehrarbeit ausgleichen. Adaptive Breite erst untersuchen, wenn verschiedene Aufgaben reproduzierbar unterschiedliche feste Breiten bevorzugen. Der frühere IQ3_S-Test sah mit adaptiver Breite 2–3 % weniger Durchsatz als beim besten festen K. [4090-Vergleich, Abschnitte 4–5](docs/performance/rtx4090-qwen4-dflash2-2026-12-05.md)

## P3 · Den gemessenen Engpass im Fork bearbeiten

Das Originalrepo misst Qwen4 auf einer RTX 5090 mit residenten NVFP4-Experten, FP8-KV, deaktivierter Vision und einem anderen Artefakt. Schon dort unterscheiden sich C++-Copy-Edit und strukturiertes JSON deutlich in der Draft-Akzeptanz. Für SM89 übernehmen wir diese Trennung der Lasten. Ein synthetischer JSON-Test dient zur Diagnose, ein Coding-Replay entscheidet über den Standard. [Originalmessung am untersuchten Stand](https://github.com/Neroued/ninfer/blob/22fefbb3784a7416c15b3995a0c1365311b95777/docs/performance/qwen4-35b-a3b.md)

| Befund im IQ4_XS-Replay | Nächster gezielter Versuch |
|---|---|
| Lange TTFT bei wiederholten Tool-Turns, viele erneut verarbeitete Prompttokens | Cache-Treffer, Restore-Zeit und tatsächlich wiederverwendete Tokens prüfen. Reclaim und Wiederherstellung am langen Folgeturn profilieren. Der Fork enthält bereits die Heap-basierte Opferauswahl. Nur bei verbleibender CPU-Wartezeit den neueren Scheduling-Ansatz untersuchen. [Lokaler Backport-Stand](docs/neroued-sm89-roadmap.md) · [Upstream-Reclaim und Scheduling](https://github.com/Neroued/ninfer/commit/2e8058461) |
| Verify dominiert auch bei warmem Expertencache | Mit Nsight Systems Transferlücken von GPU-Zeit unterscheiden. Bei einem dominanten IQ-Expertenkernel dessen reale Blockformate, geroutete Zeilen und Verify-Breiten auf SM89 messen. Eine geänderte CPU/GPU-Arbeitsteilung muss bitgleiche Expertenprodukte erhalten. |
| Proposal dominiert bei hoher Trefferquote | Bereits gruppierte QKV-/Kontextprojektionen als Baseline verwenden. Im [lokalen Drafter](src/models/qwen4_exp/dflash2.cpp) die teuerste verbleibende Stufe isolieren. Nur für diese Stufe eine Ada-Variante des [Upstream-Operatorpfads](https://github.com/Neroued/ninfer/commit/cb6b94f05) gegen den bestehenden Q8_0-Pfad testen. |
| Kalter langer Prompt dominiert, Folgeturns sind schnell | Prefill-Chunkgröße um den vorhandenen Wert 1.024 bei gleichem Prompt variieren. Erst bei identifiziertem GPU-Engpass den dominanten GDN-, Sparse-Attention- oder Expertenkernel untersuchen. Prefillgewinn gegen Workspace, TTFT und nachfolgenden Decode abwägen. |

Für jede Kerneländerung gespeicherte Blöcke mit ihren Skalen unabhängig dekodieren, reale Modellformen und Routengrenzen gegen den [numerischen Op-Vertrag](docs/maintainer/op-development.md) prüfen und anschließend P0 wiederholen. SM89-Routen über das bestehende Geräteprofil auswählen. Architekturübergreifend geteilte Änderungen benötigen die betroffenen Familien- und Plattformprüfungen. Neuquantisierung, weniger Reasoning-Tokens und verkürzter Kontext würden die Vergleichsgrundlage verändern.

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

## Freigabe

Eine Launcher- oder Kerneländerung wird Standard, wenn die gepaarten Coding-Läufe bei gleicher Qualität einen wiederholbaren Zeitgewinn zeigen und keine reproduzierbare Regression einer zugesagten Lastklasse offenbleibt. Im Ergebnisbericht pro Profil bestandene Aufgaben, langsamste Zelle, Streuung, Speicherbedarf und geprüfte Kontextlänge veröffentlichen. Bei einem klar begrenzten Vorteil die genauen Einsatzbedingungen dokumentieren. Weitere Gewinne über die gemessene Hybrid-Referenz hinaus sind offen.

| Meilenstein | Ergebnis, mit dem die nächste Entscheidung möglich ist |
|---|---|
| Hybrid als Referenz festgelegt | Abgeschlossen. Die Sessionwerte oben bleiben der Ausgangspunkt für reale Nutzung. |
| Expertencache gewählt | Gepaarte Ergebnisse für 12.000 MiB und den ersten tragfähigen Kandidaten, effektive MiB, Transfer je Token, TTFT und bestandene Patches. Bei gleichem effektivem Cache direkt zur KV-Frage übergehen. |
| Speicherprofil und Draftbreite gewählt | Das ausgewählte Paar aus Experten- und KV-Residenz ist bei langen Folgeturns und Vision tragfähig. Der K-Vergleich weist Zeit und bestätigte Tokens je Runde für Code und Tool-Aufrufe aus. |
| Änderung am Runtime-Code entschieden | Ein Profil erklärt einen ausreichend großen Anteil der Wartezeit. Für einen implementierten Kandidaten liegen Op-/Vertragstest und End-to-End-Vergleich vor. Bei fehlendem messbarem Gewinn wird der Kandidat verworfen. |
| Standardprofil freigegeben | Exakte Startparameter, getestete Hardware, schnellste und langsamste Lastklasse, Qualitätsergebnisse und Speicherreserve dokumentieren. Den bisherigen Hybridstart als reproduzierbaren Rückkehrpunkt festhalten. |
