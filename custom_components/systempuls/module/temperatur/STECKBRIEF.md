# Modul temperatur

Misst einen Temperaturfühler des Rechners, etwa den der CPU oder einer NVMe. Es liefert den aktuellen Wert und dazu
den höchsten und den tiefsten der letzten 7 Tage. Darüber führt es selbst Buch, ohne die Datenbank von Home Assistant
zu fragen.

| | |
|---|---|
| **Version** | siehe Versionshistorie, die gültige steht in `modul.json` |
| **Schnittstelle** | 1.0 |
| **Andocken** | mehrfach, je Fühler einmal |

**Dateien:** `modul.json` (Manifest), `texte.json` (Texte in 44 Sprachen), `modul.py` (die Klasse `Temperatur`:
Auswahl, Ablauf, Mittelwert), `chips.py` (Fühler finden und ablesen, merkt sich nichts), `verlauf.py` (die Stunden
der letzten 7 Tage). Tests: `tests/module/temperatur/`

## Eingänge und Ausgänge

- **Liest:** `/sys/class/hwmon` und `/sys/class/thermal`, bei NVMe und SATA dazu, an welchem Anschluss die Platte
  steckt. Alles nur lesend
- **Liefert:** drei Werte in °C mit einer Nachkommastelle. `aktuell` ist der Messwert, bei CPU-Fühlern der Mittelwert
  seit der letzten Abfrage, höchstens über eine Minute. `max_7_tage` und `min_7_tage` haben die Attribute
  `zeitpunkt`, `stunden_mit_daten` und `stunden_gesamt` (immer 168). Vollständig in `modul.json`
- **Dienste für andere Module:** keine
- **Ereignisse:** keine
- **Speichert:** `verlauf`, je Stunde `[min, Zeit, max, Zeit]`. Der Schlüssel ist die Zahl der Stunden seit 1970 als
  Text. Höchstens 168 Stunden, dazu bis zu 168 aus der Zukunft, wenn die Uhr falsch ging. Geschrieben wird
  5 Minuten nach einer Änderung und beim Stoppen

## Abhängigkeiten

Keine.

## Konfiguration

Welcher Fühler und welche der drei Werte. Beides lässt sich später ändern. Vorgeschlagen wird der beste CPU-Fühler
nach der Liste `CPU_FUEHLER` in `modul.py`, sonst der erste, der misst. Gemessen wird im Abfrageintervall der Anlage.

Die Kennung eines Fühlers ist `hwmon:<Chip>:<Name>` oder `thermal:<Art>`. Gibt es mehrere gleiche, steht dahinter,
woran er steckt: `hwmon:nvme:Composite@0000:01:00.0`.

## Ressourcenbedarf

Eine Messung je Abfrage, bei CPU-Fühlern dazwischen alle 2 Sekunden eine. Jede läuft in einem eigenen Faden, es sind
also höchstens zwei zugleich. Gemessen auf dem Testrechner mit nachgestellten Dateien: rund 0,2 ms je Abfrage und
0,06 ms für eine Messung dazwischen. Zwölf SATA-Platten brauchen zusammen rund 15 ms, denn jede sieht alle Chips durch
und liest dabei deren Anschlüsse.

## Worauf achten

**Kennungen**

- **Nummern von Linux gehören in keine Kennung.** `hwmon3`, `nvme0` und `1:0:0:0` können nach jedem Start etwas
  anderes sein. Es gilt der Name, bei gleichen Fühlern dazu die Adresse des Anschlusses (`_platz` in `chips.py`).
- **Wer den Aufbau der Kennung ändert, braucht einen Umzug.** Sonst verlieren angedockte Module ihren Fühler und den
  Verlauf. Wie das geht, zeigt `feste_kennungen`: Bis 0.3.8 stand „nvme0“ darin.
- **Auch wer hängt, zählt als gleicher Fühler mit.** Sonst bekäme einer von zweien die kurze Kennung, und die passte
  auf beide, sobald der andere wieder antwortet.
- **Manche Fühler zeigt der Kernel zweimal:** jede Thermalzone noch einmal unter `hwmon`, und `x86_pkg_temp` ist
  „Package“ von `coretemp`. Der zweite gilt als versteckt. Neu angeboten wird er nicht, wer ihn schon angedockt hat,
  behält ihn.
- **Die Liste `CPU_FUEHLER` gibt es zweimal:** hier und im Board (`systempuls-board.js`), das daran erkennt, was „CPU“
  heißt. Ein Browsertest vergleicht beide.

**Lesen**

- **Schon das Ablesen kann eine Festplatte wach halten.** Deshalb misst `lesen()` nur den eigenen Fühler, und nur
  CPU-Fühler bekommen den Takt von 2 Sekunden.
- **Jeder Zugriff kann hängen,** etwa bei einer sterbenden Platte. Ab Linux 6.18 hängen dann auch die Namen der Fühler
  am selben Chip. Fremde Chips fasst `suchen()` darum nicht an, und in den Dialogen läuft alles über `mit_frist`.
- **Nach dem Ablesen wird nachgesehen, wessen Datei das war** (`ausweis`). Wird ein Treiber neu geladen, bekommt ein
  anderer Chip seine Nummer. Sonst stünden die 81 °C einer NVMe sieben Tage lang als Höchstwert der CPU da.
- **`lesen()` und `nachmessen()` laufen gleichzeitig in verschiedenen Fäden.** Nur `lesen()` merkt sich, wo der Fühler
  steckt, `nachmessen()` benutzt das nur.
- **Der Fehler ist der Grund im Log.** `grad()` und `ablesen()` geben ohne Messwert nichts zurück, sondern werfen einen
  Fehler aus `KEIN_MESSWERT`. Was darin steht, liest der Nutzer.

**Rechnen**

- **Zwei Uhren.** Der Mittelwert benutzt `time.monotonic()`, die nie springt. Der Verlauf braucht die Uhrzeit, und die
  wird gestellt: Ein Rechner ohne Uhrenbatterie startet in der Vergangenheit.
- **Alte Stunden fallen nach Anzahl weg, nicht nach Alter.** Sonst wäre der ganze Verlauf gelöscht, wenn die Uhr einmal
  kurz vorgeht. Stunden aus der Zukunft bleiben stehen und zählen erst, wenn die Uhr dort ankommt.
- **Läuft eine Messung über die Abfrage hinaus,** zählt sie für Min und Max, aber nicht mehr für den Mittelwert.
- **Fällt die Abfrage aus, fehlt nur `aktuell`.** Min und Max stehen weiter da.
- **Die Grenzen −60 und 200 °C gelten zweimal.** Gemessenes muss dazwischen liegen, Gespeichertes darf genau darauf
  liegen, denn 199,96 wird auf 200,0 gerundet.

**Ablauf**

- **Nach `stoppen()` nimmt das Objekt nichts mehr an.** Eine späte Messung überschriebe sonst den Stand des Nachfolgers.
- **Das Format von `verlauf` ist seit 0.3.1 dasselbe.** Ändert es sich, lassen sich alte Dateien nicht mehr lesen.
  Unbrauchbares kostet nur seine Stunde, und der Main hebt den alten Inhalt auf.

## Empfohlene Tests

- **Nach jeder Änderung:** `pytest tests/module/temperatur` – 134 Tests, rund 8 Sekunden
- **Gegen die alte Fassung:** `python tests_extern/zwilling_temperatur.py` – 3.000 zufällige Veränderungen, rund
  5 Minuten. Vergleicht Auswahl, Werte, Meldungen, Speicherdatei und welche Fühler gemessen werden
- **Mit Home Assistant:** ein Fühler hängt, die anderen messen weiter, im Log steht es einmal, und Neuladen wartet nicht
  auf ihn; zwei gleiche NVMe behalten Modul, Titel und Verlauf nach einem Update von 0.3.8 und nach vertauschten Nummern;
  Unsinn in der Speicherdatei; beim Wechsel des Fühlers bleibt ein eigener Name des Moduls; nach dem Neuladen ist der
  Verlauf noch da; ohne Abfragen läuft auch der Takt nicht

## Bekannte Grenzen

- Die Adresse gehört zum Steckplatz, nicht zur Platte. Wer eine austauscht, misst mit demselben Modul an der alten Stelle
  weiter.
- Nicht jede Nummer lässt sich ersetzen: SATA-Platten an einem SAS-Controller, Fühler auf RAM-Riegeln und Thermalzonen
  derselben Art behalten bei mehreren gleichen die von Linux.
- Hat ein CPU-Fühler nach einem Treiberwechsel eine andere Nummer, findet ihn erst die nächste Abfrage. Bis dahin fehlen
  die Messungen dazwischen.
- Wie Min und Max zustande kamen, ist nur für die laufende und die vorige Stunde bekannt, und nur bis zum nächsten
  Neustart. Wird die Uhr weiter zurückgestellt, kann bis zu eine Stunde lang ein Extremwert fehlen.
- Ein hängender Zugriff lässt sich nicht abbrechen. Er endet erst mit der Störung.

## Versionshistorie

- **0.4.0 vom 31.12.2026:** Eigenes Modul, vorher in `quelle.py`, `speicher.py`, `coordinator.py`, `sensor.py` und
  `config_flow.py`. Funktion unverändert. Neu ist nur das Diagramm für die Verwaltungsseite, der höchste Wert je Stunde.
