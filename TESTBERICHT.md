# Testbericht 0.3.7

Stand 30.12.2026. Anlass war ein Prüfbericht zu 0.3.6 mit zwei Fehlern, zwei Verdachtsfällen und drei Vorschlägen zur Optimierung.
**Alle vier Fälle sind am Original bestätigt und in 0.3.7 behoben.** Beim zweiten Verdachtsfall steckte dieselbe Schwäche noch an einer
weiteren Stelle (Nummer 5). Von den drei Vorschlägen ist einer umgesetzt, die beiden anderen bringen gemessen nichts. Die Befunde der
Runden davor bleiben behoben, dazu gibt es den [Testbericht zu 0.3.6](https://github.com/lop888/systempuls/blob/v0.3.6/TESTBERICHT.md).

## Stand je Befund

| | Reproduziert | Ursache | Behebung |
|---|---|---|---|
| **1** Fremder Messwert im CPU-Verlauf (1.1) | ja, auch mit echtem Kernel | Die Messung zwischen zwei Abfragen merkte sich nur den Dateipfad. Entlädt jemand den Treiber der CPU, gibt Linux dessen Nummer an den nächsten, der sich meldet | Zum Pfad werden Chip, Gerät und Messkanal gemerkt und vor dem Ablesen verglichen, damit kein fremder Fühler angefasst wird. Danach noch einmal, falls gerade in diesem Moment gewechselt wurde. Dasselbe gilt für die reguläre Abfrage |
| **2** Leeres Modul bei der Einrichtung (1.2) | ja, bei Datenträger und Netzwerk | Genommen wurde immer das erste Ziel, auch wenn es nichts lieferte | Genommen wird das erste mit nutzbaren Werten. Liefert ein gewähltes Modul gar nichts, sagt der Dialog das und behält die Eingaben. Das gilt für alle sechs Module: RAM, CPU und Laufzeit entstanden sonst ebenfalls leer, die übrigen fehlten danach ohne Hinweis |
| **3** Mehrere hängende Laufwerke (Verdacht 1) | ja, mit echten Laufwerken | Die 10 Sekunden galten je Laufwerk, eins nach dem anderen und beim Absenden doppelt | Alle werden zugleich gefragt, höchstens 16. Beim Absenden wird jedes Ziel nur noch einmal geprüft |
| **4** Verspäteter Fehler eines alten Designs (Verdacht 2) | ja, im Browser | Der Fehlerpfad prüfte nicht, ob das Design noch gewollt ist. Das Board blieb danach auch bei neuen Werten weg | Der Hinweis kommt nur noch, wenn das zuletzt gewählte Design scheitert |
| **5** Dasselbe bei der Sprache (beim Beheben gefunden) | ja, im Browser | Kam das Wörterbuch einer schon wieder abgewählten Sprache zuletzt an, stand die Auswahl der Designs in dieser Sprache da | Es zählt die zuletzt eingestellte |

Offen ist davon nichts. Geändert sind `quelle.py` (1, 3), `config_flow.py` und `translations/` (2) und `www/systempuls-board.js` (4, 5).

| | Tests dazu |
|---|---|
| **1** | `test_nummer_geht_an_einen_fremden_fuehler`, `test_nummer_wechselt_mitten_in_der_messung`, `test_abfrage_ueberholt_das_nachmessen`, `test_treiber_neu_geladen`, auf Coordinator-Ebene `test_fremder_fuehler_unter_der_nummer_der_cpu` |
| **2** | im echten Dialog `test_einrichtung_nimmt_das_erste_brauchbare_ziel`, `test_modul_faellt_waehrend_der_einrichtung_aus`, `test_modul_fehlt_nur_kurz`, `test_gar_nichts_mehr_lesbar` |
| **3** | `test_mehrere_haengende_laufwerke`, `test_eine_platte_an_zwei_orten` |
| **4**, **5** | im Browser `test_design_scheitert_verspaetet`, `test_sprache_schnell_zweimal_umgestellt` |

## Ergebnis je Testlauf

Ausgangsstand war `systempuls-v0.3.6-github.zip`. Die Prüfsumme stimmt mit der im Prüfbericht überein.

| Testlauf | 0.3.6 | 0.3.7 |
|---|---|---|
| Beide Tests aus dem Prüfbericht, unverändert | 0 von 2 | **2 von 2** |
| Mitgelieferte Python-Suite von 0.3.6 | 379 von 379 | **379 von 379** |
| Neue Python-Tests in dieser Version | 3 von 22 | **22 von 22** |
| Python-Suite 0.3.7, Home Assistant 2026.12.4 | | **401 von 401** |
| Python-Suite 0.3.7, Home Assistant 2026.12.3 | | **401 von 401** |
| Python-Suite 0.3.7, Home Assistant 2026.10.4 | | **401 von 401** |
| Python-Suite 0.3.7, Home Assistant 2026.8.0 | | **401 von 401** |
| Browser-Suite, alle acht Designs, davon fünf Tests neu | 291 von 294 | **294 von 294** |
| 60.000 zufällige Schritte mit Treiberwechseln, fremde Werte als CPU-Temperatur | 2.507 | **0** |
| 25 Sekunden Treiberwechsel im Millisekundentakt, während drei Threads messen, fremde Werte | 140.984 | **0** |
| 1.200 zufällige Anlagen mit defekten und hängenden Laufwerken, leeres Modul angelegt | 410 | **0** |
| dabei die Auswahl der Laufwerke anders als erwartet | 0 | **0** |
| `ruff` 0.17.8 | keine Hinweise | **keine Hinweise** |
| `hassfest` 2026.12.4 | | **keine Hinweise** |

Die Python-Suite meldet „1 skipped“: Das ist die Browser-Suite, sie läuft getrennt. Die drei neuen Tests, die auch 0.3.6 besteht, halten
fest, was sich nicht ändern sollte. Von den fremden Werten im Millisekundentakt kamen 103 aus der regulären Abfrage.

## Umgebungen

**Nachgebauter Rechner aus Textdateien** (Linux, Python 3.14): die Python-Suite und die Zufallsläufe.

**Echter Kernel.** Ubuntu-Kernel 6.8 in einer virtuellen Maschine, mit den Treibern `k10temp` für die CPU und `nvme` für die Platte. Der
Prozessor ist emuliert, seine Temperatur lässt sich setzen.

| Lage | 0.3.6 | 0.3.7 |
|---|---|---|
| CPU-Treiber entladen, danach NVMe geladen: Sie bekommt `hwmon0` | 49,9 °C der NVMe als CPU | kein Wert |
| CPU-Treiber wieder da, jetzt als `hwmon1`, vor der nächsten Abfrage | 49,9 °C der NVMe | kein Wert |
| nach der nächsten Abfrage | richtig | richtig |
| CPU-Treiber neu geladen, gleiche Nummer, ohne neue Abfrage | richtig | richtig |

**Echte Laufwerke.** ext4 in Ordnern eines Netzlaufwerks (FUSE), das mitten im Betrieb nicht mehr antwortet, dazu gesunde daneben.
Gemessen im echten Dialog, die gesunden standen immer zur Wahl:

| Hängende Laufwerke | Einrichtung öffnen | Einrichtung absenden | Laufwerk hinzufügen | Hängende Zugriffe danach |
|---|---|---|---|---|
| 1 | 10 → **10 s** | 20 → **10 s** | 10 → **10 s** | 4 → **3** |
| 2 | 20 → **10 s** | 40 → **10 s** | 20 → **10 s** | 8 → **6** |
| 4 | 40 → **10 s** | 80 → **10 s** | 40 → **10 s** | 16 → **12** |

Antwortet alles, kostet das Nebeneinander kaum etwas: Drei Laufwerke zu prüfen dauert 2,7 statt 1,7 ms.

**Laufendes Home Assistant 2026.12.3 mit Browser**, darin ein nachgebauter Rechner mit 45 °C warmer CPU:

| | 0.3.6 | 0.3.7 |
|---|---|---|
| Nummer der CPU geht an eine 81 °C warme NVMe, 34 Sekunden später | „Aktuell“ 74,2 °C, „Max 7 Tage“ 81 °C | 45 °C und 45 °C |
| 6 Sekunden Lastspitze, nachdem die CPU ihre neue Nummer hat | | im Max enthalten |
| Alle Laufwerke fallen aus, während die Einrichtung offen ist | Modul fehlt danach ohne ein Wort | Hinweis, Name und Auswahl bleiben, zweites Absenden klappt |

**Umstieg** im selben Home Assistant von 0.3.6 auf 0.3.7 und wieder zurück: Eintrag, Module, Entitäts-IDs, Geräte und der 7-Tage-Verlauf
sind danach unverändert.

## Optimierungen

| Vorschlag | Gemessen | |
|---|---|---|
| Tabellen aus `/proc` je Abfrage nur einmal lesen | Bei vier Laufwerken 10 statt 16 Dateizugriffe und 0,3 ms weniger Rechenzeit. Alle 30 Sekunden sind das 0,001 % eines Kerns | **nicht geändert.** Dafür bräuchte es einen gemeinsamen Schritt vor den einzelnen Aufträgen, und nur weil die getrennt sind, hält ein hängendes Laufwerk die anderen nicht auf |
| Im Einrichtungsdialog nichts doppelt ermitteln | Beim Absenden wurden Fühler und Laufwerke zweimal gelesen | **umgesetzt**, jetzt einmal. Vor dem Speichern wird weiter neu nachgesehen |
| Temperaturverlauf je Fühler nur einmal auswerten | 6 Auswertungen je Abfrage zu je 26 µs, zusammen 0,0005 % eines Kerns | **nicht geändert** |

Die Prüfung aus Befund 1 kostet etwas: Eine Messung zwischen zwei Abfragen öffnet 5 statt 1 Datei und dauert 0,09 statt 0,005 ms. Alle
2 Sekunden sind das 0,005 % eines Kerns, unabhängig von der Zahl der CPU-Kerne.

## Was gleich geblieben ist

Speicherformat, Einstellungen, Entitäten und die Reihenfolge der Ziele: Ein funktionierendes `/config` hat weiter Vorrang. Der Weg zurück
auf 0.3.6 geht. Neu ist ein Hinweistext in allen 44 Sprachen.

## Bewusst so

Entscheidungen und Grenzen, die beim Prüfen wie Fehler aussehen können:

- **Reihenfolge beim belegten Anteil:** „Belegt Prozent“, dann 100 minus „Frei Prozent“ (beim RAM
  „Verfügbar Prozent“), dann das Attribut `belegt_prozent`, dann die Rechnung aus belegt und frei, beim
  RAM auch mit „gesamt“. Es gilt der erste, der gerade einen Messwert hat. Ein eigener Prozentwert geht
  dem Attribut also immer vor, denn das könnte älter sein. Das Attribut zählt nur, solange die Menge, an
  der es hängt, selbst einen Messwert hat.
- **Laufwerke ohne bekannten Anteil:** Dort steht weiter „/config: – %“. Mit „gesamt“ wird nicht
  gerechnet, weil manche Dateisysteme einen Teil zurückhalten.
- **Durchschnitt der Kerne:** Ausgeblendete Kerne zählen mit, auch bei der Frage, ob die CPU noch
  antwortet. In Home Assistant deaktivierte kann das Board nicht sehen. Eine Kurve der letzten Stunde
  gibt es dafür nicht. Das Terminal zeigt nur die sichtbaren Kerne selbst.
- **Ausgeblendete „Auslastung“:** Sie bleibt auch auf dem Board weg, und die Kerne ersetzen sie nicht.
  Misst dann von den sichtbaren CPU-Werten keiner mehr, heißt es „CPU: kein Signal“.
- **CPU-Auslastung und Zählerreset:** M01 betrifft nur Netzwerk und Datenträger. Die Zähler der CPU
  beginnen erst mit einem Neustart des Rechners von vorn, und dann startet auch Home Assistant neu.
- **Mehrere Änderungen während des Neuladens:** Jede löst danach ein eigenes Neuladen aus. Eine einzelne
  Änderung im normalen Betrieb lädt wie bisher genau einmal neu.
- **Netzwerk warnt nur mit „Empfangen Prozent“ oder „Senden Prozent“.** Beide sind nicht voreingestellt.
  So steht es in der README.
- **Nach einer Lücke fehlen die Werte „pro Sekunde“ einmal ein Intervall lang**, auch wenn dasselbe
  Laufwerk zurückkommt. Die zweite Messung nach 5 Sekunden gibt es nur nach einem Start und nach einer
  Änderung am Modul.
- **„Gelesen gesamt“ springt**, wenn am selben Pfad ein anderes Laufwerk mit höherem Zählerstand steckt.
  Die Langzeitstatistik zählt den Unterschied dann mit.
- **Gleichnamige Laufwerke** erkennt die Integration an einer Nummer, die Linux ab 5.15 vergibt. Auf
  älteren Kerneln fällt ein Tausch zwischen zwei Abfragen nicht auf.
- **Uhr zurückgestellt:** Von einer schon abgeschlossenen Stunde sind nur Max und Min bekannt. Lagen sie
  nach der neuen Uhrzeit, kann bis zu eine Stunde lang ein Extremwert fehlen. Bis zu 168 Stunden aus der
  Zukunft bleiben zusätzlich gespeichert.
- **Nicht jeder angehakte Wert kommt aufs Board.** Von einem Laufwerk mit nur „Gesamt“ oder „Lesen“ und
  vom RAM mit nur „Gesamt“ oder „Frei“ meldet es nur den Ausfall. Der Vitalmonitor hat Platz für einen
  Netzwerkanschluss, die Abfahrtstafel für zwei, die Zeitung für drei. Gewarnt wird für alle.
- **Armaturenbrett und Aquarium** zeigen Warnungen als Lampe oder Farbe, nicht als Text. Text gibt es
  dort nur, wenn etwas nicht antwortet.
- **Übereinander eingehängte Laufwerke:** Was obenauf liegt, folgt aus der Reihenfolge in `/proc/self/mounts`. Falsch ist die nur,
  wenn jemand ein älteres Laufwerk mit `mount --move` über ein neueres schiebt oder mit `mount --beneath` eins darunter. Unter
  systemd lehnte der Kernel das Verschieben ab. Wo es geht, hängen die Dialoge trotzdem nicht mehr.
- **Laufwerk, das nicht antwortet:** Die Dialoge warten bis zu 10 Sekunden, denn eine schlafende Platte braucht manchmal so lange. Alle
  Laufwerke werden zugleich gefragt. Ist dieselbe Platte mehrfach eingehängt, geht es bei ihr der Reihe nach bis zum ersten Ort, der
  antwortet. So bleibt ein Ort in einem toten Netzlaufwerk unberührt, wenn sie woanders zu sehen ist. Abbrechen lässt sich ein
  hängender Zugriff nicht: Je Dialogschritt bleibt einer pro Laufwerk übrig, bis die Störung endet. Für die laufende Abfrage gilt wie
  bisher die Grenze von 5 Sekunden.
- **Verdecktes Laufwerk:** Es gilt wie ein ausgehängtes. Seine Werte fehlen, im Log steht dazu nichts.
- **Jedes Laufwerk, jeder Anschluss und jeder Fühler liest für sich**, und doppelte Namen zählt `count()`. Warum, steht oben bei den
  Optimierungen und im Testbericht zu 0.3.6.
- **CPU-Fühler nach einem Treiberwechsel:** Hat er danach eine andere Nummer, findet ihn erst die nächste Abfrage. So lange fehlen die
  Messungen dazwischen. Kommt er unter derselben Nummer wieder, geht es sofort weiter. Unbemerkt bliebe nur ein Wechsel hin und zurück
  innerhalb einer einzigen Messung, also in weniger als einer Millisekunde.
- **Gleiche Fühler ohne Gerät dahinter**, etwa zwei Thermalzonen derselben Art, unterscheidet nur ihre Nummer. Tauschen sie die, fällt
  es nicht auf. Das gilt für die Abfrage und die Messungen dazwischen gleich.
- **„Modul hinzufügen“ zeigt auch Laufwerke, die da sind, aber gerade keine Werte liefern.** Wer so eines wählt, erfährt es im nächsten
  Schritt. Nur bei der ersten Einrichtung sucht Systempuls selbst aus.
- **Defekte Zeile bei CPU und RAM:** Trifft sie einen Wert, der gebraucht wird, fehlt das Modul für diese Abfrage ganz. Sonst
  stünde dort etwas Falsches, etwa ein Kern zu wenig oder ein voller Swap.

## Nicht geprüft

- Wie oft der Fall aus Befund 1 auf echten Anlagen vorkommt. Dazu muss der Treiber der CPU im laufenden Betrieb entladen werden, und ein
  anderer Fühler muss seine Nummer bekommen. Nach einem Neustart sucht Systempuls ohnehin neu.
- Echte Geräte mit Raspberry Pi oder AMD und ein echtes NAS.
- NFS, SMB, Home Assistant OS und Raspberry Pi in virtuellen Maschinen. Das lief zuletzt mit 0.3.6. Welche Laufwerke als verdeckt
  gelten, entscheidet unveränderter Code.
- Windows, denn dort läuft Systempuls nicht.
- Der neue Hinweistext in den 43 Sprachen außer Deutsch durch Muttersprachler.

## Selbst nachprüfen

Die Befehle stehen in der [README](README.md#entwicklung-und-tests).
