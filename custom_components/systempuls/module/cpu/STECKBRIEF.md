# Modul cpu

Liest, wie stark der Prozessor zu tun hat: im Ganzen und je Kern, dazu den Load (wie viele Prozesse auf ihn
warten), die Zahl der Kerne und ihren Takt.

| | |
|---|---|
| **Version** | siehe Versionshistorie, die gültige steht in `modul.json` |
| **Schnittstelle** | 1.0 |
| **Andocken** | einmal je Anlage |

**Dateien:** `modul.json` (Manifest), `texte.json` (Texte in 44 Sprachen), `modul.py` (lesen und rechnen).
Tests: `tests/module/cpu/`

## Eingänge und Ausgänge

- **Liest:** `/proc/stat` (Zähler), `/proc/loadavg` (Load) und unter `/sys/devices/system/cpu` den Takt je Kern und
  welche Kerne eingebaut sind
- **Liefert:** acht Werte. „auslastung_kern“ ist dabei keine Zahl, sondern `{Kernnummer: Prozent}`, und der Main
  macht daraus je Kern eine Entität. Vollständig in `modul.json`
- **Dienste für andere Module:** keine
- **Ereignisse:** keine
- **Speichert:** nichts. Die Zähler der letzten Messung merkt es sich nur, solange es läuft

## Abhängigkeiten

Keine.

## Konfiguration

Nur welche Werte es als Entität geben soll. Vorgeschlagen sind Auslastung, Load der letzten Minute und Kerne. Das
lässt sich jederzeit ändern. Der Takt steht nur zur Auswahl, wenn der Rechner ihn nennt.

## Ressourcenbedarf

Eine Abfrage je Intervall in einem Faden, dazu eine kurz nach dem Start. Sie öffnet zwei Dateien und je Kern eine
für den Takt. Gemessen auf dem Testrechner mit zwei Kernen, ohne Takt: rund 0,06 ms.

## Worauf achten

- **Die Auslastung braucht zwei Messungen.** Beim ersten Lesen fehlt sie. Damit sie trotzdem zur Auswahl steht,
  trägt `kann()` sie nach, und `zwei_messungen` in `modul.json` sagt dem Main, dass die zweite Messung nicht erst
  nach einem ganzen Intervall kommen soll.
- **Zwei Abfragen kurz nacheinander:** Unter 0,5 Sekunden gilt die letzte Auslastung weiter, und die gemerkten
  Zähler bleiben die alten. Sonst rechnete die nächste Messung nur noch über ein Stückchen der Zeit. Die Grenze
  steht in `gemeinsam/raten.py`, Laufwerke und Netzwerk halten sich an dieselbe.
- **Nur die ersten acht Spalten zählen.** Die Zeit von Gästen (Spalte 9 und 10) steckt schon in „user“ und
  „nice“ und wäre sonst doppelt drin. Warten auf die Platte (iowait) gilt als untätig.
- **Eine defekte `cpu`-Zeile lässt die ganze Messung scheitern, mit Absicht.** Übergeht man sie, fehlt ein Kern,
  und niemand merkt es. Alle anderen Zeilen in `/proc/stat` sind egal.
- **Der Load fehlt für sich allein.** Ist die Datei weg oder defekt, fehlen seine vier Werte, der Rest läuft
  weiter. Sie fehlen auch dann zusammen, wenn nur einer davon nicht zu lesen ist.
- **Manche Treiber schreiben statt des Takts `<unknown>`.** Der Takt ist der Durchschnitt der Kerne, die eine Zahl
  nennen. Nennt keiner eine, fehlt er.
- **Kernnummern haben Lücken.** Schaltet Linux Kern 2 ab, gibt es 0, 1 und 3. Nicht mit `range(kerne)` arbeiten.
- **`teile()` entscheidet, welche Entitäten der Main löscht.** Ein abgeschalteter Kern hat noch seinen Ordner
  `cpu3`, aber keine Zeile mehr in `/proc/stat`. Er behält seine Entität, die Lücke soll man sehen. Ein aus der
  virtuellen Maschine weggenommener hat beides nicht mehr. Lässt es sich nicht sagen, muss die Antwort leer sein,
  dann wird nichts gelöscht.
- **Springen die Zähler zurück, fehlt eine Messung.** Mehr Vorsorge braucht es nicht: Sie beginnen nur mit einem
  Neustart des Rechners von vorn, und dann startet auch Home Assistant neu.
- **`lesen()` läuft in einem Faden,** und von dort kommt auch die Meldung `stoerung("Load", …)`.

## Empfohlene Tests

- **Nach jeder Änderung:** `pytest tests/module/cpu` – 38 Tests, 2 Sekunden
- **Gegen die alte Fassung:** `python tests_extern/zwilling_kern.py` – 3.000 zufällige Veränderungen, rund 20 Sekunden
- **Mit Home Assistant:** Auslastung ist Sekunden nach dem Start da, auch bei einer Stunde Abstand; ein Kern kommt im
  Betrieb dazu und bekommt seine Entität; war `/proc/stat` beim Start nicht lesbar, kommen die Kerne später ohne
  Neuladen; ein weggenommener Kern verliert seine Entität, ein abgeschalteter nicht

## Bekannte Grenzen

- Ob es einen Kern noch gibt, prüft der Main beim Start und beim Neuladen, nicht im laufenden Betrieb.
- „Load in Prozent“ bezieht sich auf die Kerne, die gerade laufen.
- In virtuellen Maschinen fehlt der Takt meistens. Ob es an fehlenden Dateien liegt oder an ihrem Inhalt, zeigt
  `diagnose()`.

## Versionshistorie

- **0.4.0 vom 31.12.2026:** Eigenes Modul, vorher `_cpu`, `_load` und `kerne()` in `quelle.py`. Funktion
  unverändert.
