# Testbericht 0.3.8

Stand 30.12.2026. Anlass war ein unabhängiger Prüfbericht zu 0.3.7 mit sechs Befunden und einem Vorschlag zur Optimierung.
**Alle sechs Befunde sind am Original bestätigt und in 0.3.8 behoben.** Beim Nachstellen kamen zwei weitere Fehler dazu (Nummer 7 und 8),
auch sie sind behoben. Der Vorschlag ist zum Teil umgesetzt. Die Befunde der Runden davor bleiben behoben, dazu gibt es den
[Testbericht zu 0.3.7](https://github.com/lop888/systempuls/blob/v0.3.7/TESTBERICHT.md).

## Stand je Befund

| | Reproduziert | Ursache | Behebung |
|---|---|---|---|
| **1** Einrichtung wartet auf einen Fühler | ja, auch mit echtem Kernel | Die Auswahl las alle Fühler nacheinander und ohne Frist, auch wenn nur RAM gefragt war | Alle werden zugleich gefragt, höchstens 10 Sekunden lang. Wer nicht antwortet, fehlt. Je Fühler läuft nur ein Zugriff, der nächste Dialog wartet auf denselben und nur, bis dessen Frist um ist. Verfügbarkeit und Liste stammen aus einem Durchgang |
| **2** Ein CPU-Fühler hält die anderen auf | ja, auch in einem laufenden Home Assistant | Die Messungen zwischen zwei Abfragen teilten sich einen Auftrag | Jeder CPU-Fühler hat seinen eigenen, höchstens einen zugleich. Die Werte zählen einzeln |
| **3** Falscher Anschluss „Internet“ | ja | Geprüft wurde nur das Ziel, nicht die Netzmaske | Es zählen aktive Routen mit Maske 0, die beste Metrik gewinnt. Sind zwei gleich gut oder gibt es keine, steht „Internet“ an keinem Anschluss |
| **4** Unmögliche Temperatur im Verlauf | ja | Beim Laden fehlte die Prüfung, die beim Messen gilt | Dieselben Grenzen an beiden Stellen, −60 bis 200 °C. Beide Grenzen selbst sind gespeichert erlaubt, denn 199,96 wird auf 200,0 gerundet. Verworfen wird nur die Stunde, der alte Inhalt landet in `.unlesbar` |
| **5** Rücksprung in die vorige Stunde | ja | Die Zwischenstände gab es nur für eine Stunde | Es bleiben die der letzten beiden. Gespeichert wird davon weiter nichts |
| **6** Leeres `loadavg` | ja | Ein Fehler dort galt für das ganze Modul | Der Load wird für sich gelesen. Fehlt er, steht das einmal im Log, alles andere läuft weiter |
| **7** Eine NVMe nimmt alle Temperaturen mit (beim Nachstellen gefunden) | ja, mit echtem Kernel | Seit Linux 6.18 sperrt der Kernel einen Chip, solange dort eine Messung läuft, und mit ihm auch die Namen seiner Fühler. Jede Abfrage las die Namen aller Chips | Gelesen werden nur noch die Namen der Chips, die zum gesuchten Fühler passen, bei zwei gleichen nur der am richtigen Gerät |
| **8** Neuladen legt Home Assistant lahm (beim Prüfen des Entladens gefunden) | ja | Gelesen wurde in den 64 Fäden, die sich alle Integrationen teilen. Ein Zugriff, der hängt, gibt seinen nicht zurück, und jedes Neuladen band den nächsten | Systempuls liest in eigenen Fäden |

Im Prüfbericht steht zu Befund 2, die reguläre Abfrage könne weiter funktionieren. Das stimmt nur bis Linux 6.17. Home Assistant OS 18 hat
6.18.

Offen ist nichts. Geändert sind `quelle.py` (1, 2, 3, 6, 7), `coordinator.py` (2, 8), `config_flow.py` (1), `speicher.py` (4, 5) und
`const.py` (4).

| | Tests dazu |
|---|---|
| **1** | `test_auswahl_trotz_haengendem_fuehler`, `test_anderer_kanal_am_selben_chip`, `test_gleicher_fuehler_haengt`, `test_alle_fuehler_haengen`, `test_viele_haengen_zugleich`, `test_haengt_es_lange_wird_neu_gefragt`, im echten Dialog `test_einrichtung_mit_haengendem_fuehler`, `test_kaputte_platte_waehrend_der_einrichtung`, `test_faellt_beim_absenden_aus`, `test_fuehler_einmal_je_dialogschritt` |
| **2** | `test_nachmessen_haengt_nur_beim_haengenden`, `test_ein_prozessor_haengt` |
| **3** | `test_weg_ins_internet` mit zwölf Routentabellen im Format des Kernels |
| **4** | `test_unmoegliche_temperatur_kostet_nur_ihre_stunde`, `test_grenzen_der_temperatur`, zwei neue Fälle in `test_unsinn_in_der_speicherdatei` |
| **5** | `test_uhr_springt_in_die_vorige_stunde`, `test_uhrsprung_bis_zu_einer_stunde_ist_genau`, `test_geloeschte_stunde_bleibt_geloescht` |
| **6** | `test_cpu_ohne_load`, `test_load_nicht_lesbar` |
| **7** | `test_abfrage_ruehrt_fremde_chips_nicht_an`, `test_nvme_stirbt` |
| **8** | `test_neu_laden_mit_haengendem_fuehler` |

## Ergebnis je Testlauf

Ausgangsstand war `systempuls-v0.3.7-github.zip`. Die Prüfsumme stimmt mit der im Prüfbericht überein.

| Testlauf | 0.3.7 | 0.3.8 |
|---|---|---|
| `Zusatztests.py` aus dem Prüfbericht, unverändert | 2 von 8 | **8 von 8** |
| Mitgelieferte Python-Suite von 0.3.7 | 401 von 401 | **401 von 401** (1) |
| Neue Python-Tests in dieser Version | 6 von 48 | **48 von 48** |
| Python-Suite 0.3.8, Home Assistant 2026.12.4 | | **449 von 449** |
| Python-Suite 0.3.8, Home Assistant 2026.12.3 | | **449 von 449** |
| Python-Suite 0.3.8, Home Assistant 2026.10.4 | | **449 von 449** |
| Python-Suite 0.3.8, Home Assistant 2026.8.0 | | **449 von 449** |
| Browser-Suite, alle acht Designs | 294 von 294 | **294 von 294** |
| 1.400 zufällige Rechner, auf denen nichts hängt: Auswahl, Module und 28.000 Abfragen mit 0.3.7 verglichen | | **kein Unterschied** |
| 60.000 Messungen im Verlauf bei normal laufender Uhr mit 0.3.7 verglichen, auch die Speicherdatei | | **kein Unterschied** |
| 80 Mal neu laden bei hängendem Fühler, danach liest Home Assistant noch | nein | **ja** |
| `ruff` 0.17.8 | keine Hinweise | **keine Hinweise** |
| `hassfest` 2026.12.4 | | **keine Hinweise** |

(1) Zwei Stellen sind dafür überbrückt: Fünf Tests sehen eine interne Variable an, die es jetzt je CPU-Fühler gibt. Und die gestellte Uhr
der Tests galt in eigenen Fäden nicht von selbst.

Die Python-Suite meldet „1 skipped“: Das ist die Browser-Suite, sie läuft getrennt. Die sechs neuen Tests, die auch 0.3.7 besteht, halten
fest, was sich nicht ändern sollte.

## Umgebungen

**Nachgebauter Rechner aus Textdateien** (Linux, Python 3.14): die Python-Suite und die Vergleiche.

**Echter Kernel.** Eine virtuelle Maschine mit zwei NVMe, gestartet mit drei Kerneln: Linux 6.8 und 7.0 aus Ubuntu und dem Original aus Home
Assistant OS 18.4, Linux 6.18.58. Einer NVMe wird im Betrieb der Zugriff auf Speicher und Bus entzogen, danach beantwortet sie keinen Befehl
mehr. Nach 62 Sekunden gibt der Kernel auf und setzt sie zurück. Bis dahin:

| | Kernel | 0.3.7 | 0.3.8 |
|---|---|---|---|
| Temperatur der gesunden NVMe abfragen | 6.8 | 0,1 s | 0,1 s |
| | 6.18 und 7.0 | hängt mit | **0,1 s** |
| Fühler für die Auswahl suchen | alle drei | bis zum Ende der Störung | **10 s**, die gesunde ist dabei |
| gleich noch einmal, die Störung dauert an | alle drei | | **0,1 s** |
| danach alle Module prüfen | alle drei | | **0,3 s** |

**Laufendes Home Assistant 2026.12.3** als eigener Prozess, mit einem nachgebauten Rechner mit zwei Prozessoren. Der Fühler des ersten blockiert
wirklich, es ist eine Pipe, in die niemand schreibt:

| | 0.3.7 | 0.3.8 |
|---|---|---|
| 4,5 Sekunden Lastspitze mit 93 °C am zweiten Prozessor | fehlt, Max bleibt bei 52 °C | **Max 93 °C** |
| „Modul Temperatur hinzufügen“ | nach 40 s noch nicht offen | **nach 10 s**, mit allen Fühlern, die antworten |
| Home Assistant beenden | 30,7 s | **0,7 s** |

**Umstieg** im selben Home Assistant von 0.3.7 auf 0.3.8 und wieder zurück: Eintrag, Module, Entitäts-IDs und der 7-Tage-Verlauf sind danach
unverändert.

## Optimierung

Vorgeschlagen war eine gemeinsame Liste der Geräte und Kanäle je Messrunde. Durch Befund 7 liest jede Abfrage ohnehin nur noch, was sie braucht:

| | Dateizugriffe je Abfrage | Rechenzeit je Abfrage | Anteil an einem Kern bei 30 s |
|---|---|---|---|
| Modell aus dem Prüfbericht, 12 Fühler angedockt | 324 → **192** | 8,8 → **6,2 ms** | 0,029 → **0,021 %** |
| Mini-PC mit 11 Fühlern, 2 angedockt | 38 → **23** | 0,83 → **0,59 ms** | 0,003 → **0,002 %** |

Die gemeinsame Liste brächte bei zwölf Fühlern noch einmal 5 ms, beim Mini-PC 0,2 ms. **Nicht umgesetzt:** Dafür bräuchte es einen Schritt vor
den einzelnen Aufträgen, auf den alle warten.

Zwei Dinge kosten jetzt mehr. Ein eigener Faden statt eines geliehenen braucht je Messung 0,02 ms mehr Rechenzeit. Und die Suche für die Auswahl
dauert 5 statt 0,4 ms, weil alle Fühler zugleich gefragt werden.

## Was gleich geblieben ist

Speicherformat, Einstellungen, Entitäten, Übersetzungen, das Board und die Kennungen der Fühler. Der Weg zurück auf 0.3.7 geht.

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
- **Uhr zurückgestellt:** Wie Min und Max zustande kamen, weiß Systempuls nur für die laufende und die vorige Stunde, und nur bis zum nächsten
  Neustart. Springt die Uhr weiter zurück, kann bis zu eine Stunde lang ein Extremwert fehlen. Bei einem Sprung in eine frühere Stunde fehlt
  außerdem die älteste der 168, denn die ist dann schon gelöscht. Bis zu 168 Stunden aus der Zukunft bleiben zusätzlich gespeichert.
- **Nicht jeder angehakte Wert kommt aufs Board.** Von einem Laufwerk mit nur „Gesamt“ oder „Lesen“ und
  vom RAM mit nur „Gesamt“ oder „Frei“ meldet es nur den Ausfall. Der Vitalmonitor hat Platz für einen
  Netzwerkanschluss, die Abfahrtstafel für zwei, die Zeitung für drei. Gewarnt wird für alle.
- **Armaturenbrett und Aquarium** zeigen Warnungen als Lampe oder Farbe, nicht als Text. Text gibt es
  dort nur, wenn etwas nicht antwortet.
- **Übereinander eingehängte Laufwerke:** Was obenauf liegt, folgt aus der Reihenfolge in `/proc/self/mounts`. Falsch ist die nur,
  wenn jemand ein älteres Laufwerk mit `mount --move` über ein neueres schiebt oder mit `mount --beneath` eins darunter. Unter
  systemd lehnte der Kernel das Verschieben ab. Wo es geht, hängen die Dialoge trotzdem nicht mehr.
- **Laufwerk oder Fühler, der nicht antwortet:** Die Dialoge warten bis zu 10 Sekunden, denn eine schlafende Platte braucht manchmal so lange.
  Alle werden zugleich gefragt, höchstens 16. Ist dieselbe Platte mehrfach eingehängt, geht es bei ihr der Reihe nach bis zum ersten Ort, der
  antwortet. So bleibt ein Ort in einem toten Netzlaufwerk unberührt, wenn sie woanders zu sehen ist. Hängt ein Laufwerk schon beim Suchen
  und ein anderes erst beim Lesen, sind es zweimal 10 Sekunden. Für die laufende Abfrage gilt wie bisher die Grenze von 5 Sekunden.
- **Abbrechen lässt sich ein hängender Zugriff nicht.** Von den Dialogen bleibt je Laufwerk und Fühler höchstens einer übrig, bis die Störung
  endet. Hängt er länger als 5 Minuten, darf der nächste Dialog einen neuen versuchen. Von der laufenden Abfrage bleibt einer übrig, bei
  CPU-Fühlern zwei, und jedes Neuladen versucht es einmal neu. Sie laufen in eigenen Fäden und halten nichts anderes auf.
- **Hängt einer von zwei gleichen Fühlern**, zeigt die Auswahl den anderen gleich mit Gerät, zum Beispiel „nvme · Composite (nvme1)“. Ohne das
  Gerät wäre seine Kennung nicht mehr eindeutig, sobald der erste wieder misst.
- **„Internet“ steht nicht am VPN**, wenn es nur 0.0.0.0/1 und 128.0.0.0/1 über die Standardroute legt, obwohl der Verkehr dann hindurchgeht.
  Er läuft außerdem über den Anschluss dahinter, und der ist auch ohne VPN da. Setzt ein VPN selbst die bevorzugte Standardroute, steht es
  am VPN. Ohne IPv4 steht es nirgends.
- **Load:** Die drei Werte und „Load Prozent“ fehlen zusammen, auch wenn nur einer davon nicht zu lesen ist.
- **Verdecktes Laufwerk:** Es gilt wie ein ausgehängtes. Seine Werte fehlen, im Log steht dazu nichts.
- **Jedes Laufwerk, jeder Anschluss und jeder Fühler liest für sich**, und doppelte Namen zählt `count()`. Warum, steht oben bei der
  Optimierung und in den Testberichten zu 0.3.6 und 0.3.7.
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

- Eine wirklich sterbende Platte. In der virtuellen Maschine erholt sich die NVMe, sobald der Kernel sie zurücksetzt.
- Befund 3 mit einem echten VPN. Die Routentabellen sind im Format des Kernels nachgebaut.
- Echte Geräte mit Raspberry Pi oder AMD und ein echtes NAS.
- NFS, SMB und Raspberry Pi in virtuellen Maschinen. Das lief zuletzt mit 0.3.6. Welche Laufwerke als verdeckt gelten, entscheidet
  unveränderter Code.
- Windows, denn dort läuft Systempuls nicht.
- Die Texte in den 43 Sprachen außer Deutsch durch Muttersprachler. In dieser Version ist keiner dazugekommen.

## Selbst nachprüfen

Die Befehle stehen in der [README](README.md#entwicklung-und-tests).
