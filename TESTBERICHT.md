# Testbericht 0.3.6

Stand 29.12.2026. Anlass war ein Prüfbericht zu 0.3.5 mit vier Grenzfällen und einem Patch dazu. **Alle vier sind am Original
bestätigt und in 0.3.6 behoben.** Der Patch ist nur zum Teil übernommen, weil er auch einwandfreie Laufwerke ausgeblendet hätte.
Dieselbe Schwäche wie bei Befund 4 steckte auch beim Netzwerk, beim RAM und bei den Einhängepunkten (Nummer 5). Zwei weitere
fanden sich, als NFS- und SMB-Server, Automount, Home Assistant OS, Raspberry Pi und AMD in virtuellen Maschinen nachgestellt
wurden (Nummern 6 und 7). Auch das ist alles behoben. Die Befunde der Runden davor bleiben behoben, dazu gibt es den
[Testbericht zu 0.3.5](https://github.com/lop888/systempuls/blob/v0.3.5/TESTBERICHT.md).

## Ergebnis je Testlauf

Ausgangsstand war `systempuls-v0.3.5-github.zip`. Die Prüfsumme stimmt mit der im Prüfbericht überein, der Inhalt mit dem Tag
`v0.3.5`. „Patch“ ist 0.3.5 mit dem unveränderten Patch aus dem Prüfbericht.

| Testlauf | 0.3.5 | Patch | 0.3.6 |
|---|---|---|---|
| Vier Zusatztests aus dem Prüfbericht, unverändert | 0 von 4 | 4 von 4 | **4 von 4** |
| Mitgelieferte Python-Suite von 0.3.5 | 303 von 303 | 303 von 303 | **303 von 303** |
| Neue Python-Tests in dieser Version | 28 von 76 | 40 von 76 | **76 von 76** |
| Python-Suite 0.3.6, Home Assistant 2026.12.3 | | | **379 von 379** |
| Python-Suite 0.3.6, Home Assistant 2026.10.4 | | | **379 von 379** |
| Python-Suite 0.3.6, Home Assistant 2026.8.0 | | | **379 von 379** |
| Browser-Suite, alle acht Designs, davon ein Test neu | 288 von 289 | | **289 von 289** |
| 5.000 zufällige Folgen von Ein- und Aushängen, falsch beurteilt | 2.354 | 2.928 | **0** |
| 120.000 zufällige Speicherinhalte, Absturz oder Zeitpunkt in der Zukunft | 3.092 | 0 | **0** |
| 40.000 zufällige Inhalte von `/proc/diskstats`, Belegung verloren | 24.616 | 4.844 | **0** |
| 30.000-mal fremde Zeilen in sechs Tabellen aus `/proc` beschädigt, Werte oder Auswahl verändert | 16.397 | 15.019 | **0** |
| Lesezeit bei 2.000 Einhängepunkten, etwa ein großer ZFS-Server | 2,0 ms | | **4,9 ms** |
| `ruff` 0.17.8 | 2 Hinweise (Tests) | | **keine Hinweise** |
| `hassfest` 2026.12.3 | | | **keine Hinweise** |

Umgebung: Linux, Python 3.14, Chromium mit Playwright. Die Python-Suite meldet „1 skipped“: Das ist die Browser-Suite, sie
läuft getrennt. Die sieben Tests, die im Prüfbericht unter Windows ausgeschlossen waren, sind hier enthalten und bestanden.

## Befunde

| | Ursache | Behebung |
|---|---|---|
| **1** Überlagerte Einhängepunkte | Netzlaufwerke wurden in `/proc/self/mounts` übersprungen, auch wenn sie ein lokales Laufwerk verdeckten. Mit einem wirklich toten Netzlaufwerk hing dann der Dialog zum Hinzufügen | Es zählt, was obenauf liegt. Was am selben Pfad oder darunter vorher eingehängt war, ist verdeckt. Es fehlt und wird nicht angefasst |
| **2** Führende Null im Stundenschlüssel | Die Prüfung ließ „01“ durch, die Auswertung sucht „1“ | Nur die Schreibweise von Systempuls gilt. Stehen beide da, bleibt „1“ |
| **3** Zeitpunkt aus einer anderen Stunde | Geprüft wurde nur, ob es den Zeitpunkt geben kann | Beide Zeitpunkte müssen in ihrer Stunde liegen. Sonst fällt nur diese Stunde weg |
| **4** Defekte Zeile in `/proc/diskstats` | Sie brach das Lesen für alle Laufwerke ab | Sie wird übersprungen. Gehört sie zum angedockten Laufwerk, fehlt nur dessen Durchsatz |
| **5** Dasselbe in `net/dev`, `net/route`, `meminfo` und `self/mounts` (beim Beheben gefunden) | Wie bei 4. Es fehlten alle Anschlüsse, die Auswahl der Anschlüsse, der ganze RAM oder alle Laufwerke | Alle Tabellen aus `/proc` werden auf dieselbe Weise gelesen: Eine defekte Zeile kostet nur, wozu sie gehört |
| **6** Lokales Laufwerk in einem Ordner eines Netzlaufwerks (beim Simulieren gefunden) | Die Dialoge fragten jedes Laufwerk ohne Zeitgrenze. War der Server weg, hingen sie | Sie warten höchstens 10 Sekunden auf ein Laufwerk und lassen es dann weg |
| **7** CPU-Temperatur bei älteren AMD Ryzen (beim Simulieren gefunden) | Vorgeschlagen wurde „Tctl“. Der zeigt dort absichtlich 10 bis 27 °C zu viel | Gibt es „Tdie“, wird der vorgeschlagen. Auf dem Board heißt auch er „CPU“ |

Zu 3: Stunden aus der Zukunft, die in sich stimmen, bleiben gespeichert und zählen, sobald die Uhr dort ist. Zufällige Verläufe mit
springender Uhr, geschrieben mit jeder Version seit 0.2.1, bestehen die strengere Prüfung vollständig.

## Bewertung des Patches

**Übernommen:** die strengere Prüfung der Stunden (2 und 3) und das Überspringen defekter Zeilen (4). Das gilt jetzt für alle
Tabellen aus `/proc` und auch dann, wenn eine Zeile kein gültiges UTF-8 ist.

**Anders gelöst:** die Einhängepunkte (1). Der Patch verwirft jeden Pfad, der mehrfach in der Liste steht. Geprüft mit echten
Laufwerken, der Container mit Docker 29.10:

| Lage | Zu sehen ist | 0.3.5 | Patch | 0.3.6 |
|---|---|---|---|---|
| Totes Netzlaufwerk über einer Platte | Netzlaufwerk | hängt | richtig | **richtig** |
| Totes Netzlaufwerk eine Ebene höher | Netzlaufwerk | hängt | hängt | **richtig** |
| Platte über einem Netzlaufwerk (umgekehrte Reihenfolge) | Platte | richtig | fehlt | **richtig** |
| Platte über einem Automount von systemd, so bindet auch Home Assistant OS USB-Platten ein | Platte | richtig | fehlt | **richtig** |
| Zwei Platten am selben Pfad | die zweite | richtig | fehlt | **richtig** |
| Docker: USB-Platte, eingehängt nach dem Start des Containers | USB-Platte | richtig | fehlt | **richtig** |
| Docker: danach ein totes Netzlaufwerk darüber | Netzlaufwerk | hängt | richtig | **richtig** |
| Platte auf sich selbst gebunden, auch samt Unterordnern | Platte | richtig | fehlt | **richtig** |

**Nicht übernommen:** `Counter` statt `labels.count()`. Bis etwa zehn Fühler je Chip ist `count()` schneller (7 Fühler: 1,1 statt
1,5 µs). Bei einem Server mit 57 Fühlern spart `Counter` 0,04 ms. Beides ist in einer Abfrage nicht zu merken.

## Messauftrag: Dateizugriffe bei mehreren Fühlern

Gemessen mit `strace` an einem nachgestellten Intel-Rechner mit 6 Chips, 14 Fühlern und 5 Thermalzonen:

| Angedockte Fühler | Zugriffe je Abfrage | mit gemeinsamer Liste | CPU-Zeit | mit gemeinsamer Liste |
|---|---|---|---|---|
| 1 | 40 | 40 | 0,9 ms | 0,9 ms |
| 2 | 80 | 41 | 1,6 ms | 0,9 ms |
| 4 | 160 | 43 | 3,5 ms | 1,0 ms |
| 8 | 320 | 47 | 6,4 ms | 1,0 ms |

**Nicht geändert.** Eine gemeinsame Liste ginge, wenn sie je Abfrage neu entsteht, sie bräuchte aber einen eigenen Schritt mit
eigenem Zeitlimit vor den einzelnen Aufträgen. Gewonnen wären selbst bei 8 Fühlern und 30 Sekunden Abstand 0,02 % eines Kerns. Die
Suche liest nur Namen und keine Messwerte, sie weckt also auch keine Festplatte.

## Probe im laufenden Home Assistant

Home Assistant 2026.12.3 mit echten ext4-Laufwerken. Das Netzlaufwerk ist ein FUSE-Dateisystem, das nie antwortet, so wie sshfs
mit totem Server.

| Im Betrieb | 0.3.5 | 0.3.6 |
|---|---|---|
| Netzlaufwerk legt sich über das angedockte Laufwerk | dessen Werte fehlen, die Abfrage hängt | dessen Werte fehlen, nichts hängt |
| Währenddessen „Datenträger hinzufügen“ | hängt | Dialog kommt sofort |
| Netzlaufwerk wieder weg | Belegung sofort da, Durchsatz eine Abfrage später | ebenso |
| Defekte Zeile in `/proc/diskstats` | alle Laufwerke „nicht verfügbar“ | alle Werte bleiben |
| Defekte Zeile in `/proc/meminfo` | der ganze RAM „nicht verfügbar“ | alle Werte bleiben |

## Simulierte Anlagen

Alles in virtuellen Maschinen (QEMU), mit echtem Linux-Kernel und echten Treibern, aber ohne echte Hardware. In Home Assistant OS
lief das ganze Home Assistant, sonst die Messung samt den Abfragen hinter den Dialogen.

**NFS- und SMB-Server, Automount.** Ubuntu 24.04 mit systemd, NFS 4.2 und SMB 3.1.1. „Server weg“ heißt: Er antwortet mitten im
Betrieb nicht mehr. NFS und SMB verhielten sich gleich.

| Lage | 0.3.5 | Patch | 0.3.6 |
|---|---|---|---|
| Netzlaufwerk über einer Platte, Server läuft | Größe des NAS, Durchsatz der Platte | richtig | **richtig** |
| Derselbe Fall, Server weg | Dialog hängt | richtig | **richtig** |
| Netzlaufwerk eine Ebene höher, Server weg | Dialog hängt | Dialog hängt | **richtig** |
| Platte über dem Netzlaufwerk, Server weg | richtig | Platte fehlt | **richtig** |
| Platte in einem Ordner des Netzlaufwerks, Server weg | Dialog hängt | Dialog hängt | **Dialog nach 10 s, ohne diese Platte** |
| Automount mit lokaler Platte | richtig | Platte fehlt | **richtig** |

**Home Assistant OS 18.4.** Das echte Abbild mit Supervisor 2026.10.4. Netzwerkspeicher und USB-Platten hängt der Supervisor als
Automount ein. Der Patch hätte dort jede so eingebundene USB-Platte ausgeblendet. Home Assistant 2026.12.3 lief mit 0.3.6 in einem
eigenen Container mit denselben Einhängungen, denn der fertige war von der Testumgebung aus nicht zu laden. Ein totes NAS störte
nichts. Beim Abziehen der USB-Platte fielen nur deren Werte aus.

**Raspberry Pi 3.** Emuliert, mit dem Kernel aus Home Assistant OS 18.5. CPU-Fühler, Last, RAM, SD-Karte, Netzwerk und Laufzeit
stimmten. Der Takt fehlte, weil der Emulator ihn nicht nachbildet.

**AMD.** Der echte Treiber `k10temp` mit nachgebildeten Prozessoren. Vorgeschlagen wird beim Ryzen 5 3600 „Tctl“, beim Ryzen 7
2700X und beim Threadripper 2950X „Tdie“. Die Temperatur steht bei diesen dreien im Emulator fest auf 0. Beim älteren Phenom ließ
sie sich setzen, 52,5 und 88,0 °C kamen richtig an. Um wie viel „Tctl“ abweicht, steht im Treiber: 20 °C bei 1600X, 1700X und
1800X, 10 °C beim 2700X und 27 °C bei den Threadrippern der Reihen 1900 und 2900.

## Was gleich geblieben ist

Speicherformat, Einstellungen und Sprachen. Geändert sind nur `quelle.py`, `speicher.py` und auf dem Board der Name von „Tdie“. Der
Weg zurück auf 0.3.5 geht.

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
- **Laufwerk, das nicht antwortet:** Die Dialoge warten je Laufwerk bis zu 10 Sekunden, denn eine schlafende Platte braucht manchmal
  so lange. Für die laufende Abfrage gilt wie bisher die Grenze von 5 Sekunden.
- **Verdecktes Laufwerk:** Es gilt wie ein ausgehängtes. Seine Werte fehlen, im Log steht dazu nichts.
- **Jeder Fühler sucht für sich**, und doppelte Namen zählt `labels.count()`. Warum, steht oben bei Patch und Messauftrag.
- **Defekte Zeile bei CPU und RAM:** Trifft sie einen Wert, der gebraucht wird, fehlt das Modul für diese Abfrage ganz. Sonst
  stünde dort etwas Falsches, etwa ein Kern zu wenig oder ein voller Swap.

## Nicht geprüft

- Echte Geräte mit Raspberry Pi oder AMD und ein echtes NAS. Alles oben ist simuliert.
- Der fertige Home-Assistant-Container in Home Assistant OS.
- Eine echte defekte Zeile in `/proc`. Sie ist untergeschoben, denn von sich aus schreibt der Kernel so etwas nicht.
- Wie oft die Fälle auf echten Anlagen vorkommen.

## Selbst nachprüfen

Die Befehle stehen in der [README](README.md#entwicklung-und-tests).
