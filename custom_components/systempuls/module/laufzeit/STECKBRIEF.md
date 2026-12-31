# Modul laufzeit

Sagt, seit wann der Rechner und seit wann Home Assistant läuft. Außerdem merkt es sich, ob Home Assistant vor dem
letzten Start geordnet beendet wurde. Wenn nicht, etwa nach einem Absturz oder einem Stromausfall, geht „Unsauber
beendet“ an.

| | |
|---|---|
| **Version** | siehe Versionshistorie, die gültige steht in `modul.json` |
| **Schnittstelle** | 1.0 |
| **Andocken** | einmal je Anlage |

**Dateien:** `modul.json` (Manifest), `texte.json` (Texte in 44 Sprachen), `modul.py` (lesen, rechnen, merken).
Tests: `tests/module/laufzeit/`

## Eingänge und Ausgänge

- **Liest:** `/proc/uptime` (Rechner), `/proc/self/stat` (Home Assistant), dazu die Uhr und die Zeit seit dem Start
  des Kernels
- **Liefert:** zwei Startzeiten (in UTC), zwei Laufzeiten in Stunden und „Unsauber beendet“ als ja oder nein.
  Vollständig in `modul.json`
- **Dienste für andere Module:** keine
- **Ereignisse:** `unsauber_beendet`, einmal beim ersten Start nach einem ungeordneten Ende. Beim bloßen Neuladen
  kommt es nicht noch einmal, der Wert bleibt bis zum nächsten Neustart an
- **Speichert:** drei Merker, sofort beim Starten und beim Stoppen: `prozess` (welcher Lauf von Home Assistant das
  war), `sauber` (nein, solange es läuft) und `unsauber` (der Befund). Sie heißen seit 0.2 so, ein Wechsel der
  Fassung verliert nichts. Der Main löscht sie erst, wenn das Modul abgedockt wird

## Abhängigkeiten

Keine.

## Konfiguration

Nur welche Werte es als Entität geben soll. Vorgeschlagen sind beide Startzeiten und „Unsauber beendet“. Das lässt
sich jederzeit ändern.

## Ressourcenbedarf

Eine Abfrage je Intervall in einem Faden, sie öffnet zwei Dateien. Gemessen auf dem Testrechner: rund 0,02 ms.

## Worauf achten

- **So funktioniert „Unsauber beendet“:** Beim Starten schreibt das Modul „sauber: nein“, beim Stoppen „ja“. Findet
  ein neuer Lauf von Home Assistant noch das Nein, hat niemand mehr gestoppt.
- **Beim Starten wird sofort gesichert,** nicht irgendwann später. Der Absturz kann jederzeit kommen.
- **`PROZESS` steht auf Modulebene, und da muss es bleiben.** Nur daran erkennt das Modul, ob bloß neu geladen wurde.
  In `__init__()` oder `starten()` wäre jedes Neuladen ein neuer Lauf, und der Befund wäre weg.
- **Das Ereignis kommt erst nach dem Sichern.** Scheitert das Sichern, versucht es der Main neu, und sonst käme es
  doppelt.
- **`stoppen()` schreibt nur, wenn `starten()` durchlief.** Sonst machte ein gescheiterter Start aus dem Absturz ein
  geordnetes Ende. Ein zweites Stoppen schreibt auch nichts, denn dann kann schon das nächste Modul laufen.
- **„Unsauber beendet“ steht auch dann da, wenn nichts zu messen ist.** Es ist gemerkt, nicht gemessen. Das Board
  baut darauf (`GEMERKT` in `systempuls-board.js`) und schreibt „Laufzeit: kein Signal“, wenn nur noch dieser Wert
  kommt. Zur Auswahl steht er nur zusammen mit einem gemessenen, allein lohnt er kein Modul.
- **Beide Uhren direkt nacheinander ablesen.** Schon ein paar Millisekunden dazwischen, und „HA gestartet“ steht nach
  dem nächsten Neuladen eine Sekunde daneben.
- **`/proc/uptime` rundet auf 10 ms,** deshalb gilt die genauere Zeit vom Kernel, solange beide weniger als eine
  Sekunde auseinanderliegen. Weicht die Datei stärker ab, läuft Home Assistant in einem LXC-Container, und dann gilt
  dessen Laufzeit.
- **Startzeiten zittern nicht.** Der Zeitabgleich zupft ständig an der Uhr, und jede andere Sekunde wäre ein neuer
  Eintrag in der Datenbank. Neu gesetzt wird erst bei mehr als 30 Sekunden Unterschied, dann hat jemand die Uhr
  gestellt.
- **`/proc/self/stat` von hinten lesen.** Vorn steht der Name des Prozesses in Klammern, und der darf selbst
  Leerzeichen und Klammern enthalten. Gezählt wird ab der letzten.
- **Jede Hälfte fehlt für sich.** Ohne `/proc/uptime` bleibt „HA gestartet“ da und umgekehrt.

## Empfohlene Tests

- **Nach jeder Änderung:** `pytest tests/module/laufzeit` – 61 Tests, 2 Sekunden
- **Gegen die alte Fassung:** `python tests_extern/zwilling_kern.py` – 3.000 zufällige Veränderungen, rund 20 Sekunden
- **Mit Home Assistant:** abschießen (`kill -9`) und neu starten, dann muss „Unsauber beendet“ an sein und nach einem
  Neuladen an bleiben; danach geordnet neu starten, dann ist es aus. Beides auch direkt nach dem Update von 0.3.9

## Bekannte Grenzen

- Was vor dem Andocken war, weiß das Modul nicht. Nach dem Hinzufügen steht „Unsauber beendet“ immer erst einmal auf
  aus.
- War die Integration beim Absturz ausgeschaltet oder gerade am Neuladen, bleibt er unbemerkt.
- Nach dem Einspielen einer Sicherung geht „Unsauber beendet“ zu Unrecht an, bis zum nächsten Neustart. Sie
  entstand im laufenden Betrieb, also steht darin „sauber: nein“.
- Es unterscheidet nicht zwischen Absturz und Stromausfall. Einen Hinweis gibt „Rechner gestartet“: Hat es sich
  geändert, war der ganze Rechner aus.

## Versionshistorie

- **0.4.0 vom 31.12.2026:** Eigenes Modul, vorher `_laufzeit` in `quelle.py` und der Merker in `coordinator.py`. Neu
  ist nur das Ereignis.
