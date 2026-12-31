# Aufbau von Systempuls

> Der Main verwaltet die Module. Die Module liefern die Funktionen. Der Anwender entscheidet, welche Funktionen er benötigt.

## Vorher und nachher

**Bis 0.3.9** war Systempuls ein Block. Neue Funktionen brauchten Änderungen an bis zu acht Dateien, und ein Programmfehler an einer Stelle nahm alle Werte mit.

```mermaid
flowchart TD
  HA[Home Assistant] --> CF[config_flow] & CO[coordinator] & SE[sensor, binary_sensor] & BO[board]
  CF --> QU[quelle.py: RAM, CPU, Temperatur, Laufwerke, Netzwerk, Laufzeit]
  CO --> QU
  CO --> SP[speicher.py]
  SE --> CO
  CF & SE --> WE[werte.py: Katalog aller Werte]
```

**Ab 0.4.0** kennt der Main kein Modul beim Namen. Er liest Steckbriefe (`modul.json`) und spricht mit jedem Modul über denselben Vertrag.

```mermaid
flowchart TD
  HA[Home Assistant] <--> M
  subgraph M[main/]
    V[Verwaltung] --- A[Abfrage] --- K[Kommunikation] --- G[Gedächtnis] --- O[Oberfläche, Dialoge, Entitäten]
  end
  M <-->|Vertrag 1.0 in gemeinsam/| R[ram] & C[cpu] & T[temperatur] & D[datentraeger] & N[netzwerk] & L[laufzeit] & B[board]
  M <-->|derselbe Vertrag, nach Freigabe| E[Erweiterungen in eigenen Integrationen]
```

| | 0.3.9 | 0.4.0 |
|---|---|---|
| Neues Modul | Eingriff in bis zu 8 Dateien | ein neuer Ordner, sonst nichts |
| Programmfehler in einem Modul | alle Werte weg | nur dieses Modul, mit Neustart |
| Etwas ändern (Haken, Modul, Intervall) | alles lädt neu | nur das betroffene Modul |
| Modul abschalten | nur entfernen, samt Entitäten | deaktivieren, Entitäten und Daten bleiben |
| Module von anderen | nicht möglich | als Erweiterung |

## Die Ordner

```
custom_components/systempuls/
  __init__.py  config_flow.py  sensor.py  binary_sensor.py  repairs.py  diagnostics.py
                    Eingänge für Home Assistant, ohne eigene Logik
  main/             verwaltet und misst nichts
  gemeinsam/        der Vertrag und Helfer, hängt an nichts
  module/<id>/      je Funktion ein Ordner
  translations/     erzeugt aus den texte.json, nicht von Hand ändern
```

### main/

| Datei | Aufgabe |
|---|---|
| `verzeichnis.py` | Module suchen, Steckbriefe prüfen, Versionen vergleichen, Kreise finden, Programmcode laden |
| `vertragspruefung.py` | hält sich ein Modul an den Vertrag? Liest nur den Text |
| `verwaltung.py` | starten, stoppen, neu starten, Änderungen am Eintrag nachziehen |
| `ueberwachung.py` | Betriebszustände, erlaubte Übergänge, Regeln für Neustarts |
| `platz.py` | ein angedocktes Modul: was gewünscht ist und wie es gerade dasteht |
| `schnittstellen.py` | was ein laufendes Modul vom Main bekommt, und das Aufräumen danach |
| `abfrage.py` | die Abfrage je Intervall, zugleich das Lebenszeichen; prüft jede Antwort |
| `kommunikation.py` | Messwerte, Ereignisse und Dienste zwischen Modulen |
| `ressourcen.py` | eigene Fäden für blockierende Zugriffe, geteilte Taktgeber |
| `gedaechtnis.py` | die gemeinsame Speicherdatei, je Modul ein eigenes Fach |
| `entitaeten.py` | Geräte und Entitäten |
| `einrichtung.py`, `dialoge.py` | was zur Wahl steht, und die Dialoge von Home Assistant |
| `fenster.py`, `www/` | die Verwaltungsseite |
| `oberflaeche.py` | Seiten und Karten der Module anmelden |

## Regeln

1. Ein Modul importiert nur aus `gemeinsam/`, der Standardbibliothek und seinem eigenen Ordner.
2. Der Main nennt kein Modul beim Namen. Was er wissen muss, steht in `modul.json`.
3. Module reden nur über den Main miteinander.
4. Entitäten, Speicherdatei und Zeitlimits gehören dem Main.
5. Neue Funktion heißt neuer Ordner. Muss dafür der Main geändert werden, fehlt etwas im Vertrag, und das wird dort ergänzt, nicht als Ausnahme.

`tests/test_aufbau.py` prüft das bei jedem Lauf, ohne ein Modul beim Namen zu kennen.

## Betriebszustände

```mermaid
stateDiagram-v2
  [*] --> Startet
  Startet --> Betriebsbereit
  Startet --> Gestört
  Betriebsbereit --> Eingeschränkt: einzelne Werte fehlen
  Betriebsbereit --> Gestört: keine Antwort, Fehler
  Eingeschränkt --> Betriebsbereit
  Gestört --> Betriebsbereit
  Gestört --> Startet: nächster Versuch
  Betriebsbereit --> WirdBeendet
  WirdBeendet --> Deaktiviert: vom Nutzer
  WirdBeendet --> Wartet: Abhängigkeit fehlt
  WirdBeendet --> Startet: Neustart
  Deaktiviert --> Startet: nur durch den Nutzer
  Wartet --> Startet: Abhängigkeit oder Freigabe da
  state "Wird beendet" as WirdBeendet
```

Dazu kommen „Nicht eingerichtet“ (eine Einstellung fehlt oder steht auf „aus“) und „Inkompatibel“ (falsche Schnittstelle, kaputter Steckbrief, Verstoß gegen den Vertrag). Welcher Zustand auf welchen folgen darf, steht in `ueberwachung.py`.

- **Neustarts:** nach 10 s, 1, 5 und 30 min, danach stündlich. Bei einem Programmfehler höchstens drei, dann ist Schluss und unter „Reparaturen“ steht eine Meldung. Nach 10 Minuten ohne Fehler zählt alles von vorn.
- **Hängende Zugriffe** werden nie verdoppelt, auch nicht nach Neustart oder Neuladen.
- **Stoppen:** nichts Neues annehmen, Laufendes bis zu 5 s zu Ende bringen, `stoppen()` rufen, alles freigeben. Erst danach darf ein neues Objekt starten.

## Kommunikation

Nach jeder Abfrage bekommt jedes Modul die Werte, die es laut `modul.json` von anderen braucht. Zuerst werden die abgefragt, die niemanden brauchen, dann die nächsten. Fällt ein Modul aus oder wird es abgeschaltet, bekommen seine Abnehmer einmal eine leere Lieferung und rechnen mit der nächsten Abfrage ohne den alten Wert weiter. Ein bloßer Neustart fällt ihnen nicht auf. Läuft der Empfänger gerade nicht, zählt von den Messwerten nur der letzte. Ereignisse warten, höchstens 100. Ein deaktiviertes Modul sammelt nichts.

## Erweiterungen

Home Assistant und HACS ersetzen bei einem Update den ganzen Ordner einer Integration. Nachinstallierte Module liegen deshalb nicht in Systempuls, sondern jedes in einer eigenen kleinen Integration, in deren Unterordner `systempuls/`. Systempuls lädt selbst nichts aus dem Netz.

Beim Suchen werden nur JSON-Dateien gelesen. Programmcode läuft erst, wenn ein Administrator genau diese Dateien freigegeben hat. Gemerkt wird die Prüfsumme aller Dateien, eine Änderung braucht eine neue Freigabe. Eine Abschottung ist das nicht: Freigegebener Code hat alle Rechte von Home Assistant.

## Versionen

- **Schnittstelle** (`gemeinsam/modul.py`): eine für alle, derzeit 1.0
- **Main und jedes Modul**: Fassung und Datum der letzten Änderung. `tests/module.json` merkt sich den Fingerabdruck, ein vergessenes Hochzählen fällt im Test auf.

## Was bewusst nicht drin ist

- Keine eigene Überwachungsschleife: Die Abfrage zeigt schon, ob ein Modul lebt.
- Kein Hochladen von ZIP-Dateien und kein eigener Katalog: Das kann HACS besser und sicherer.
- Keine Zustands-Entität je Modul: Wer sich um Ausfälle kümmern muss, sieht sie unter „Reparaturen“.
