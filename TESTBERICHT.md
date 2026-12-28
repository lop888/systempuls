# Testbericht 0.3.3

Stand 28.12.2026. Anlass war ein Prüfbericht zu 0.3.1 mit acht Befunden (F01 bis F08). **Alle acht
ließen sich in 0.3.1 nachstellen und genauso in der veröffentlichten 0.3.2. In 0.3.3 sind sie
behoben.** Die Änderungen aus 0.3.2 sind vollständig enthalten.

## Ergebnis

| Prüfung | 0.3.2 | 0.3.3 |
|---|---|---|
| Python-Suite mit Home Assistant 2026.12.3 | 228 von 228 | **252 von 252** |
| Python-Suite mit Home Assistant 2026.10.4 | 228 von 228 | **252 von 252** |
| Python-Suite mit Home Assistant 2026.8.0 | 228 von 228 | **252 von 252** |
| Browser-Suite, alle acht Designs | 61 von 61 | **204 von 204** |
| Zusatztests aus dem Prüfbericht, wörtlich | 6 von 14 | **14 von 14** |
| Testsuiten von 0.3.1 und 0.3.2, unverändert | | **563 von 563** |
| Zufallstest: beliebige Auswahl und Ausfälle in allen Designs | 929 von 4.000 Boards falsch | **0 von 4.000 Boards falsch** |
| `hassfest` von Home Assistant 2026.12.3 | ohne Beanstandung | **ohne Beanstandung** |
| `ruff` | 6 Stilhinweise | **keine** |

Umgebung: Linux (Ubuntu 24.04, Kernel 6.18), Python 3.14.6, für die Browser-Suite Python 3.13 und
Chromium 159 mit Playwright 1.63. Die Python-Suite meldet „1 skipped“: Das ist die Browser-Suite, sie
läuft getrennt.

- **Gegenprobe:** Mit dem Code von 0.3.2 schlagen 121 der neuen und geänderten Tests fehl. Die übrigen
  halten fest, was schon richtig war.
- **Zufällige Fehlschläge:** Die Python-Suite lief 36-mal hintereinander ohne Fehler, `test_mittel` aus
  dem Prüfbericht 150-mal.

## Befunde

| | Ursache | Behebung |
|---|---|---|
| **F01** Netzwerk nur in Prozent | Prozentwerte zählten nicht als Grund, einen Anschluss zu zeigen | Sie reichen jetzt aus. Alle acht Designs zeigen sie, Armaturenbrett und Aquarium färben auch das Netzwerk |
| **F02** Belegung zu niedrig | Ersatzweise galt belegt durch „gesamt“ | Die Integration gibt den genauen Anteil als Attribut mit. Ist er nicht bekannt, steht dort „/config: – %“ statt einer Zahl oder einer Entwarnung. Die Rechnung beim RAM ist unverändert |
| **F03** Laufzeit fällt aus | Das Modul fehlte in der Ausfallprüfung | Es zählt jetzt mit. „Unsauber beendet“ bleibt bei einem echten Ausfall stehen und zählt dabei nicht |
| **F04** Kerne fallen aus | Kernwerte stehen in einer Liste, die die Prüfung übersprang | Jeder Kern zählt einzeln. Gemeldet wird erst, wenn alle fehlen |
| **F05** Kerne kommen nicht wieder | Kern-Entitäten entstanden nur beim Einrichten | Sie entstehen, sobald ein Kern Werte liefert. IDs bleiben, nichts wird doppelt angelegt |
| **F06** Falscher Durchsatz | Die Messung hing nur am Pfad | Sie hängt jetzt am Gerät und beginnt nach jeder Lücke neu |
| **F07** Mittelwert | Schon verwendete Messungen zählten bei der nächsten Abfrage noch einmal | Es gilt, was die README sagt: seit der letzten Abfrage, höchstens eine Minute. Läuft gerade eine Messung, gehört sie zum Zeitraum davor |
| **F08** Zeitpunkt in der Zukunft | Gefiltert wurde nur nach vollen Stunden | Ein Wert zählt erst, wenn sein Zeitpunkt vorbei ist. Gelöscht wird nichts, denn nach einem Start geht die Uhr oft nur kurz nach |

**Dabei zusätzlich gefunden und behoben**

- War von einem Laufwerk oder vom RAM nur eine Menge angehakt, warnte das Board nie.
- Waren nur die einzelnen Kerne angehakt, warnte es auch bei 100 % nicht, und sechs Designs zeigten gar
  keine CPU.
- Module, deren Werte das Board nicht zeigt, fielen unbemerkt aus. Armaturenbrett und Aquarium nannten
  Ausfälle nie beim Namen.
- In der Zeitung stand eine volle CPU nirgends, wenn eine andere Meldung die Schlagzeile war.
- Netzwerkanschlüsse hatten denselben Fehler wie Laufwerke in F06. Nach einem Laufwerk, das zehn Minuten
  lang nicht antwortete, war die nächste Rate 21-mal zu hoch.
- Kerne, die im Betrieb dazukommen, erschienen erst nach dem Neuladen.
- Ging die Uhr länger als 7 Tage vor und wurde dann gestellt, blieben Max und Min leer, bis die falsche
  Uhrzeit wirklich erreicht war.
- Fünf Kleinigkeiten auf dem Board, sie stehen im [Changelog](CHANGELOG.md).

## Im laufenden Home Assistant

Home Assistant 2026.12.3 mit echter Oberfläche. Die Fehler wurden wirklich ausgelöst: ein Dateisystem mit
Reserve gefüllt, `/proc/stat` und `/proc/uptime` verdeckt, eine Leitung ausgelastet.

| Lage | 0.3.2 | 0.3.3 |
|---|---|---|
| Laufwerk laut `df` zu 90 % voll | „Alles im normalen Bereich.“ | „/mnt/wechsel 89,8 %“ |
| Netzwerk zu 97 bis 98 % ausgelastet | „Alles im normalen Bereich.“ | „eth0 97,41 %“ |
| Keine Daten zur Laufzeit | „Alles im normalen Bereich.“ | „Laufzeit: kein Signal“ |
| Keine Daten zur CPU, nur Kerne angehakt | „Alles im normalen Bereich.“ | „CPU: kein Signal“ |
| CPU-Daten kommen zurück | Kerne bleiben „nicht verfügbar“ | Kerne nach zwei Abfragen wieder da |
| 13 s mit 45 °C, Abfrage von Hand, 13 s mit 85 °C, Abfrage | „Aktuell“ 63,8 °C | „Aktuell“ 85 °C |

Laufwerkswechsel am selben Pfad mit echten ext4-Dateisystemen, erste Messung danach:

| Wechsel | 0.3.2 | 0.3.3 |
|---|---|---|
| zwischen zwei Abfragen | Schreiben 6.980 MiB/s | kein Wert |
| mit bemerkter Lücke | Lesen 2.515 MiB/s | kein Wert |
| neues Laufwerk mit demselben Gerätenamen | Lesen 239 MiB/s | kein Wert |
| zweite Messung, 200 MiB gelesen | richtig | richtig |

## Was gleich geblieben ist

- **Update:** Eine unter 0.3.2 eingerichtete Installation lief nach dem Update weiter. Alle 23 Entitäten
  behielten ihre IDs, Max und Min 7 Tage ihre Werte samt Zeitpunkt. Auch der Weg zurück auf 0.3.2 geht.
- **Schneller Start aus 0.3.2:** Nach dem Neuladen sind CPU-Last und Raten nach 5,2 Sekunden da, auch
  wenn nur alle 60 Sekunden abgefragt wird.
- **Speicherformat und Einstellungen** sind unverändert.
- **Sprachen:** Alle 44 sind dabei, keine Sprachdatei wurde geändert. Mit der üblichen Auswahl steht in
  allen 352 Kombinationen aus Sprache und Design Wort für Wort dasselbe wie in 0.3.2. Mit zwei Meldungen
  und einem Ausfall ragt bei 320, 360 und 1100 Pixeln Breite kein Text über den Rand.
- **Designs:** Mit der üblichen Auswahl sehen alle acht genauso aus wie in 0.3.2, verglichen wurden
  Bildschirmfotos Punkt für Punkt.
- **Offenes Board:** Nach 1.200 zufälligen Zustandswechseln stand immer dasselbe da wie nach dem
  Neuladen der Seite.
- **Datenbank:** Das neue Attribut `belegt_prozent` wird nicht aufgezeichnet, das ist nachgeprüft.

## Bewusst so

Entscheidungen und Grenzen, die beim Prüfen wie Fehler aussehen können:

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
- **Durchschnitt der Kerne:** Ausgeblendete Kerne zählen mit, in Home Assistant deaktivierte kann das
  Board nicht sehen. Eine Kurve der letzten Stunde gibt es dafür nicht. Das Terminal zeigt nur die Kerne
  selbst. Ist „Auslastung“ angehakt, aber ausgeblendet, bleibt sie auch auf dem Board weg.
- **Nicht jeder angehakte Wert kommt aufs Board.** Von einem Laufwerk mit nur „Gesamt“ oder „Lesen“ und
  vom RAM mit nur „Gesamt“ oder „Frei“ meldet es nur den Ausfall. Der Vitalmonitor hat Platz für einen
  Netzwerkanschluss, die Abfahrtstafel für zwei, die Zeitung für drei. Gewarnt wird für alle.
- **Armaturenbrett und Aquarium** zeigen Warnungen als Lampe oder Farbe, nicht als Text. Text gibt es
  dort nur, wenn etwas nicht antwortet.

## Geänderte Tests

Die Testsuiten von 0.3.1 und 0.3.2 bestehen auch ohne diese Änderungen. In 0.3.3 weichen vier mitgelieferte
Tests davon ab:

- `test_ausfall_wird_nicht_beschoenigt` suchte „planmäßig“ in einem Text, in dem aus „ß“ schon „ss“
  geworden war. Diese Prüfung konnte nie anschlagen. Außerdem gilt sie jetzt für alle acht Designs.
- `test_einheit_wird_bei_offenem_board_umgestellt` schlug fehl, wenn währenddessen die Minute umsprang.
  Die Uhr steht jetzt still.
- `test_dateien_vollstaendig` und `test_board_kennt_dieselben_sprachen`: nur `re.DOTALL` statt `re.S`
  und Ähnliches, wie `ruff` es will.

Das nachgestellte Home Assistant der Browser-Tests (`nachbau.js`) kennt jetzt auch mehrere Kerne und
Attribute.

## Nicht geprüft

- Home Assistant OS, Raspberry Pi und AMD. Der Test im laufenden Betrieb lief in einer virtuellen Maschine;
  CPU-Fühler und Linkgeschwindigkeit waren dort nachgestellt.
- F08 mit einer wirklich verstellten Rechneruhr. Geprüft ist es mit gestellter Uhr in den Tests, mit
  88.000 zufälligen Zeitsprüngen in derselben Stunde und mit 33.000 Auswertungen bei Sprüngen bis zu sechs
  Wochen: nie ein Zeitpunkt in der Zukunft, nie ein Wert von außerhalb der 7 Tage.
- Die Installation über Marketplace oder HACS. Das geht erst, wenn die Version auf GitHub steht.

## Selbst nachprüfen

Die Befehle stehen in der [README](README.md#entwicklung-und-tests).
