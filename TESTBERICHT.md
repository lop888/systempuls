# Testbericht 0.3.5

Stand 28.12.2026. Anlass war eine Sammlung von Testideen aus mehreren Projekten: Welche Fälle gab es hier noch nicht?
**Zwei davon haben einen Fehler gezeigt (S01 und L01), beide sind in 0.3.5 behoben.** Die Befunde der Runden davor bleiben
behoben, dazu gibt es den [Testbericht zu 0.3.4](https://github.com/lop888/systempuls/blob/v0.3.4/TESTBERICHT.md).

## Ergebnis

| Prüfung | 0.3.4 | 0.3.5 |
|---|---|---|
| Python-Suite mit Home Assistant 2026.12.3 | 272 von 272 | **303 von 303** |
| Browser-Suite, alle acht Designs | 280 von 280 | **288 von 288** |
| Neue Fälle aus der Sammlung | 16 von 31 | **31 von 31** |
| `ruff` | keine Hinweise | **keine Hinweise** |

Umgebung: Linux, Python 3.14, Chromium mit Playwright. Die Python-Suite meldet „1 skipped“: Das ist die Browser-Suite, sie
läuft getrennt.

## Befunde

| | Ursache | Behebung |
|---|---|---|
| **S01** Start scheitert an einer kaputten Speicherdatei | Der gespeicherte Stand wurde ungeprüft übernommen | Jeder Eintrag wird beim Laden einzeln geprüft. Was sich nicht verwenden lässt, fällt weg und liegt vollständig in `.storage/systempuls.<Kennung>.unlesbar`, im Log steht ein Hinweis |
| **L01** Laufwerk mit Lesefehler steht nicht im Log | Der Fehler wurde beim Lesen des Laufwerks still übergangen | Beginn (mit Ursache) und Ende stehen je einmal im Log |

S01 wurde mit 13 Arten von Schäden geprüft, von „ist gar kein Verzeichnis“ bis „Zeitpunkt im Jahr 300000“. Der Rest des Verlaufs
bleibt jeweils erhalten, und nach dem nächsten Speichern ist die Datei wieder in Ordnung.

## Ohne Befund

Diese Fälle sind neu als Test dabei und waren schon in 0.3.4 richtig:

- Ein Netzwerkanschluss fehlt beim Start und kommt später dazu.
- Swap: belegt, leer und im Betrieb abgeschaltet.
- Im Dialog ist kein Wert angehakt, und danach doch. Und es gibt nichts mehr auszuwählen, weil alles schon angedockt ist.
- Entfernen, während Home Assistant startet oder während ein Laufwerk hängt: Es bleibt nichts zurück.
- Entfernen und neu hinzufügen: gleiche Entitäten, der 7-Tage-Verlauf beginnt neu.
- 20-mal neu laden: Es bleibt nichts liegen.
- Die Beispielkarte in der README: Alle genannten Entitäten gibt es wirklich.
- Board mit beliebigen Werten und Ausfällen, 25 Fälle je Design: nie Rohtext, und nach einem Wechsel steht dasselbe da wie frisch
  geladen (beim Terminal ohne diesen Vergleich, dort steht auch die Kurve der Zeit davor).

## Was gleich geblieben ist

Speicherformat, Einstellungen, Sprachen und Board: An diesen Dateien wurde nichts geändert. Der Weg zurück auf 0.3.4 geht, solange
die Speicherdatei in Ordnung ist.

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

## Nicht geprüft

- Diese Version mit Home Assistant 2026.8.0 und 2026.10.4. 0.3.4 lief damit; geändert ist seitdem nur Python-Code ohne neue
  Schnittstellen von Home Assistant.
- Home Assistant OS, Raspberry Pi und AMD.
- Ein echtes Laufwerk mit Lesefehler, er ist nachgestellt.

## Selbst nachprüfen

Die Befehle stehen in der [README](README.md#entwicklung-und-tests).
