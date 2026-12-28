# Testbericht 0.3.4

Stand 28.12.2026. Anlass war eine Nachprüfung von 0.3.3 mit drei neuen Befunden (B01, B02 und M01).
**Alle drei ließen sich in 0.3.3 nachstellen und sind in 0.3.4 behoben.** Beim Testen im laufenden Home
Assistant fiel ein vierter Fehler auf (Z01), auch er ist behoben. Die acht Befunde aus der Runde davor
(F01 bis F08) bleiben behoben, dazu gibt es den
[Testbericht zu 0.3.3](https://github.com/lop888/systempuls/blob/v0.3.3/TESTBERICHT.md).

## Ergebnis

| Prüfung | 0.3.3 | 0.3.4 |
|---|---|---|
| Gegenproben aus dem Prüfbericht, wörtlich | 0 von 3 | **3 von 3** |
| Python-Suite mit Home Assistant 2026.12.3 | 252 von 252 | **272 von 272** |
| Python-Suite mit Home Assistant 2026.10.4 | 252 von 252 | **272 von 272** |
| Python-Suite mit Home Assistant 2026.8.0 | 252 von 252 | **272 von 272** |
| Browser-Suite, alle acht Designs | 204 von 204 | **280 von 280** |
| Testsuiten von 0.3.1, 0.3.2 und 0.3.3, unverändert | | **1.019 von 1.019** |
| Zufallstest: beliebige Auswahl, Ausfälle und ausgeblendete Entitäten | 1.168 von 4.000 Boards falsch | **0 von 4.000 Boards falsch** |
| `hassfest` von Home Assistant 2026.12.3 | ohne Beanstandung | **ohne Beanstandung** |
| `ruff` | keine Hinweise | **keine Hinweise** |

Umgebung: Linux (Ubuntu 24.04, Kernel 6.18), Python 3.14.6, für die Browser-Suite Python 3.13 und
Chromium 159 mit Playwright 1.63. Die Python-Suite meldet „1 skipped“: Das ist die Browser-Suite, sie
läuft getrennt.

- **Gegenprobe:** Mit dem Code von 0.3.3 schlagen 78 der neuen und geänderten Tests fehl. Die übrigen
  halten fest, was schon richtig war.
- **Zufallstest:** Die Zustände darin sind absichtlich extrem, die Zahl für 0.3.3 sagt also nichts
  darüber, wie oft so etwas im Alltag vorkommt. Das Soll rechnet ein eigenes Programm, das den Code des
  Boards nicht kennt. Es prüft Meldungen, Warnstufen, Ausfälle, belegte Anteile und den sichtbaren Text.

## Befunde

| | Ursache | Behebung |
|---|---|---|
| **B01** 35 % und „CPU: kein Signal“ | Der Durchschnitt zählte ausgeblendete Kerne mit, die Ausfallprüfung nicht | Der Durchschnitt gehört jetzt selbst zu den geprüften Werten. „Kein Signal“ steht erst dort, wenn alle Kerne fehlen |
| **B02** „– %“ statt 87,4 % | Geprüft wurde, ob es den Prozentwert gibt, nicht ob er einen Messwert hat | Es gilt der erste Wert, der gerade misst. Die Reihenfolge steht unter [Bewusst so](#bewusst-so) |
| **M01** Alte Rate nach einem Zählerreset | Die Regel für schnelle Doppelabfragen griff vor der Prüfung, ob der Zähler gesunken ist | Der Rücksprung wird zuerst geprüft und ist sofort die neue Basis. Das gilt für Netzwerk und Datenträger |
| **Z01** Änderung geht verloren, wenn die Integration gerade neu lädt | Systempuls meldete sich erst am Ende der Einrichtung für Änderungen an | Es meldet sich als Erstes an. Was währenddessen geändert wird, kommt mit einem weiteren Neuladen gleich danach an |

B01 und B02 sind an der gemeinsamen Auswertung behoben, an den acht Designs wurde nichts geändert. Z01
betraf neue und entfernte Module, geänderte Werte und das Abfrageintervall. Meist dauert das Neuladen nur
Millisekunden, bei einem Laufwerk oder Fühler, der nicht antwortet, bis zu 5 Sekunden.

**Mit derselben Ursache, zusätzlich behoben**

- War die CPU das einzige Modul oder schwiegen auch alle anderen, hieß es im Fall B01 „HA-Server: kein
  Signal“.
- B02 trat genauso auf, wenn „Belegt Prozent“ selbst angehakt war und fehlte, sogar wenn „Frei Prozent“
  noch einen Messwert hatte.
- Fehlte „Frei Prozent“, stand bei „Frei“ auf Vitalmonitor und Blaupause ein Strich, obwohl der belegte
  Anteil bekannt war. Beide zusammen sind immer 100 %.

## Im laufenden Home Assistant

Home Assistant 2026.12.3 mit echter Oberfläche. Die Kerne verschwanden wirklich aus `/proc/stat`, das
Laufwerk war ein echtes ext4 mit Reserve. „Frei Prozent“ wurde für B02 von Hand auf „nicht verfügbar“
gesetzt, die Zählerstände des Anschlusses für M01 waren nachgestellt. Für Z01 antwortete ein Fühler nicht,
sodass das Neuladen 5 Sekunden dauerte.

| Lage | 0.3.3 | 0.3.4 |
|---|---|---|
| Sichtbarer Kern fehlt, der ausgeblendete misst 0,4 % | „0,4 %“ und „CPU: kein Signal“ | „0,4 %“, keine Meldung zur CPU |
| Beide Kerne fehlen | „CPU: kein Signal“ | „CPU: kein Signal“ |
| Laufwerk zu 91,1 % voll, „Frei Prozent“ fehlt | „/mnt/wechsel: – %“ | „/mnt/wechsel 91,1 %“ als Warnung |
| Zähler springt direkt nach einer Abfrage auf null | 10 Mbit/s, danach kein Wert | kein Wert, danach 10 Mbit/s |
| Während des Neuladens kommt ein Laufwerk dazu | bleibt „nicht verfügbar“ | Werte sind nach dem Neuladen da |
| Während des Neuladens Intervall von 30 auf 20 s gestellt | weiter alle 30 s | alle 20 s |

## Was gleich geblieben ist

- **Update:** Eine unter 0.3.3 eingerichtete Installation lief nach dem Update weiter. Alle 25 Entitäten
  behielten ihre IDs, ausgeblendete blieben ausgeblendet, Max und Min 7 Tage behielten ihre Werte. Auch
  der Weg zurück auf 0.3.3 geht.
- **Speicherformat, Einstellungen, Sprachen und Designs:** An diesen Dateien wurde nichts geändert.
- **Schnelle Doppelabfrage:** Unter einer halben Sekunde gilt die letzte Rate weiter, solange kein Zähler
  sinkt. Die nächste Rate gilt dann für die ganze Zeit seit der letzten echten Messung.
- **Aussehen:** In acht Lagen, darunter die übliche Auswahl, Warnungen und ein Ausfall aller Werte, sehen
  alle Designs genauso aus wie in 0.3.3. Verglichen wurden 128 Bildschirmfotos Punkt für Punkt.
- **Offenes Board:** Auf 4.000 weiteren Zufallsboards stand nach einem Zustandswechsel immer dasselbe da
  wie nach dem Neuladen der Seite. Ausgenommen ist die Kurve der letzten Stunde, sie enthält auch die
  Werte davor.
- **Keine neuen Lücken durch M01:** Auf dem Testrechner sank in 23.000 schnellen Lesungen unter Last kein
  Zähler von Netzwerk oder Datenträger. Die strengere Prüfung schlug dort also nie ohne Grund an.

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

## Geänderte Tests

Kein mitgelieferter Test wurde abgeschwächt oder entfernt. Neu sind 3 Fälle für die Messung, 17 für das
Neuladen und 76 für das Board. `test_datentraeger_und_netzwerk` prüft zusätzlich den Zählerreset kurz
nach einer Abfrage, und `zeige()` in den Browser-Tests kann jetzt Entitäten ausblenden.

## Nicht geprüft

- Home Assistant OS, Raspberry Pi und AMD. Der Test im laufenden Betrieb lief in einer virtuellen Maschine;
  der CPU-Fühler war dort nachgestellt.
- Ein Zählerreset an einer echten Netzwerkkarte.
- Die Installation über Marketplace oder HACS. Das geht erst, wenn die Version auf GitHub steht.

## Selbst nachprüfen

Die Befehle stehen in der [README](README.md#entwicklung-und-tests).
